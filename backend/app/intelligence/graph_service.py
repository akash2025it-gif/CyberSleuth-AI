"""NetworkX-backed entity relationship graph strictly sourced from parsed case evidence."""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

import networkx as nx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.retrieval import (
    cite_bank,
    cite_caf,
    cite_cdr,
    cite_ipdr,
    get_case_file_lookup,
    sanitize_untrusted_evidence_text,
)
from app.models.case_memory import CaseIndicator
from app.models.evidence_records import BankTransaction, CAFRecord, CDRRecord, IPDRRecord
from app.models.user import User
from app.parsers.common import normalize_phone_token
from app.schemas.intelligence import (
    GraphEdgeItem,
    GraphNodeItem,
    RelationshipGraphResponse,
    SourceCitationItem,
)
from app.services.audit_service import append_audit_log
from app.services.case_service import _get_isolated_case


def build_case_relationship_graph(
    db: Session,
    *,
    case_id: uuid.UUID,
    officer: User,
    node_types: set[str] | None = None,
    classification_filter: str | None = None,
    min_weight: int = 1,
    search_query: str | None = None,
) -> RelationshipGraphResponse:
    """
    Construct a NetworkX relationship graph exclusively from parsed records and verified case indicators.
    Every edge retains underlying database/source references; name-only nodes never auto-merge identities.
    """
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    file_map = get_case_file_lookup(db, case_id=case.id)

    cdrs = list(db.execute(select(CDRRecord).where(CDRRecord.case_id == case.id)).scalars().all())
    ipdrs = list(db.execute(select(IPDRRecord).where(IPDRRecord.case_id == case.id)).scalars().all())
    cafs = list(db.execute(select(CAFRecord).where(CAFRecord.case_id == case.id)).scalars().all())
    banks = list(
        db.execute(select(BankTransaction).where(BankTransaction.case_id == case.id)).scalars().all()
    )
    indicators = list(
        db.execute(select(CaseIndicator).where(CaseIndicator.case_id == case.id)).scalars().all()
    )

    graph = nx.Graph()
    node_meta: dict[str, dict[str, Any]] = {}
    edge_agg: dict[tuple[str, str, str], dict[str, Any]] = {}
    ambiguity_notices: list[str] = []

    def _add_node(
        node_id: str,
        ntype: str,
        label: str,
        subtitle: str | None = None,
        source: SourceCitationItem | None = None,
        ambiguity: str | None = None,
    ) -> None:
        if node_id not in node_meta:
            node_meta[node_id] = {
                "id": node_id,
                "node_type": ntype,
                "label": label,
                "subtitle": subtitle,
                "ambiguity_warning": ambiguity,
                "sources": [],
                "seen_src": set(),
            }
            graph.add_node(node_id)
        if ambiguity and not node_meta[node_id]["ambiguity_warning"]:
            node_meta[node_id]["ambiguity_warning"] = ambiguity
        if source is not None:
            skey = f"{source.record_type}:{source.record_id}"
            if skey not in node_meta[node_id]["seen_src"] and len(node_meta[node_id]["sources"]) < 15:
                node_meta[node_id]["seen_src"].add(skey)
                node_meta[node_id]["sources"].append(source)

    def _add_edge(
        u: str,
        v: str,
        edge_type: str,
        classification: str,
        label: str,
        confidence_note: str,
        source: SourceCitationItem,
        directed: bool = True,
    ) -> None:
        a, b = (u, v) if directed or u <= v else (v, u)
        key = (a, b, edge_type)
        if key not in edge_agg:
            edge_agg[key] = {
                "source": a,
                "target": b,
                "edge_type": edge_type,
                "classification": classification,
                "directed": directed,
                "weight": 0,
                "label": label,
                "confidence_note": confidence_note,
                "sources": [],
                "seen_src": set(),
            }
            graph.add_edge(a, b)
        agg = edge_agg[key]
        agg["weight"] += 1
        skey = f"{source.record_type}:{source.record_id}"
        if skey not in agg["seen_src"] and len(agg["sources"]) < 20:
            agg["seen_src"].add(skey)
            agg["sources"].append(source)

    # Track IMEIs shared across multiple numbers to attach ambiguity warnings
    imei_phones: dict[str, set[str]] = defaultdict(set)
    for rec in cdrs:
        if rec.imei and rec.calling_number:
            imei_phones[rec.imei].add(rec.calling_number)

    for rec in cdrs[:2000]:
        cit, _ = cite_cdr(rec, file_map)
        if rec.calling_number:
            _add_node(f"phone:{rec.calling_number}", "phone", rec.calling_number, "MSISDN", cit)
        if rec.called_number:
            _add_node(f"phone:{rec.called_number}", "phone", rec.called_number, "MSISDN", cit)
        if rec.calling_number and rec.called_number and rec.calling_number != rec.called_number:
            _add_edge(
                f"phone:{rec.calling_number}",
                f"phone:{rec.called_number}",
                "CALLED",
                "direct_evidence",
                "CDR Call / SMS",
                "Direct telecom CDR record linking calling and called parties.",
                cit,
            )
        if rec.imei and rec.calling_number:
            shared = len(imei_phones[rec.imei]) > 1
            amb = (
                f"Shared IMEI observed with {len(imei_phones[rec.imei])} numbers."
                if shared
                else None
            )
            _add_node(f"imei:{rec.imei}", "imei", rec.imei, "Handset IMEI", cit, amb)
            _add_edge(
                f"phone:{rec.calling_number}",
                f"imei:{rec.imei}",
                "USED_IMEI",
                "direct_evidence",
                "Used IMEI",
                "IMEI captured alongside MSISDN in CDR record.",
                cit,
            )
        if rec.imsi and rec.calling_number:
            _add_node(f"imsi:{rec.imsi}", "imsi", rec.imsi, "SIM IMSI", cit)
            _add_edge(
                f"phone:{rec.calling_number}",
                f"imsi:{rec.imsi}",
                "USED_IMSI",
                "direct_evidence",
                "Used IMSI",
                "IMSI captured alongside MSISDN in CDR record.",
                cit,
            )

    for imei_val, phones in imei_phones.items():
        if len(phones) > 1:
            ambiguity_notices.append(
                f"IMEI {imei_val} appears across {len(phones)} numbers ({', '.join(sorted(phones)[:4])}); multi-SIM or shared handset possible."
            )

    # CAF links (direct subscriber attribution)
    caf_names: dict[str, set[str]] = defaultdict(set)
    for caf in cafs[:1000]:
        cit, _ = cite_caf(caf, file_map)
        sub_name = sanitize_untrusted_evidence_text(caf.subscriber_name, max_len=80).cleaned_text
        if sub_name:
            caf_names[sub_name.lower()].add(caf.msisdn or str(caf.id))
        if caf.msisdn:
            _add_node(f"phone:{caf.msisdn}", "phone", caf.msisdn, "MSISDN", cit)
        if sub_name and caf.msisdn:
            pid = f"person:caf:{caf.id}"
            _add_node(
                pid,
                "person",
                sub_name,
                f"CAF Subscriber ({caf.operator_name or 'Telecom'})",
                cit,
            )
            _add_edge(
                pid,
                f"phone:{caf.msisdn}",
                "SUBSCRIBER_OF",
                "direct_evidence",
                "CAF Subscriber",
                "Direct subscriber link recorded in CAF KYC evidence.",
                cit,
            )
        if sub_name and caf.imei_at_activation:
            _add_node(
                f"imei:{caf.imei_at_activation}",
                "imei",
                caf.imei_at_activation,
                "Activation IMEI",
                cit,
            )
            if caf.msisdn:
                _add_edge(
                    f"phone:{caf.msisdn}",
                    f"imei:{caf.imei_at_activation}",
                    "ACTIVATED_IMEI",
                    "direct_evidence",
                    "Activation IMEI",
                    "IMEI recorded in CAF activation record.",
                    cit,
                )

    # IPDR links
    for ipdr in ipdrs[:1000]:
        cit, _ = cite_ipdr(ipdr, file_map)
        if ipdr.source_ip:
            _add_node(f"ip:{ipdr.source_ip}", "ip_address", ipdr.source_ip, "Source IP", cit)
        if ipdr.destination_ip:
            _add_node(f"ip:{ipdr.destination_ip}", "ip_address", ipdr.destination_ip, "Destination IP", cit)
        if ipdr.public_ip:
            _add_node(
                f"ip:{ipdr.public_ip}",
                "ip_address",
                ipdr.public_ip,
                "Public / NAT IP",
                cit,
                "NAT/public IP may be shared across multiple subscribers.",
            )
        if ipdr.source_ip and ipdr.destination_ip:
            _add_edge(
                f"ip:{ipdr.source_ip}",
                f"ip:{ipdr.destination_ip}",
                "CONNECTED_IP",
                "direct_evidence",
                "IPDR Session",
                "Direct IP session recorded in IPDR.",
                cit,
            )
        if ipdr.source_ip and ipdr.public_ip and ipdr.source_ip != ipdr.public_ip:
            _add_edge(
                f"ip:{ipdr.source_ip}",
                f"ip:{ipdr.public_ip}",
                "NAT_TRANSLATION",
                "direct_evidence",
                "NAT Public IP",
                "Private-to-public NAT mapping from IPDR record.",
                cit,
            )
        if ipdr.subscriber_id and ipdr.source_ip:
            sub_phone = normalize_phone_token(ipdr.subscriber_id)
            if sub_phone:
                _add_node(f"phone:{sub_phone}", "phone", sub_phone, "MSISDN", cit)
                _add_edge(
                    f"phone:{sub_phone}",
                    f"ip:{ipdr.source_ip}",
                    "SUBSCRIBER_IP",
                    "direct_evidence",
                    "IPDR Subscriber",
                    "Subscriber ID recorded in IPDR session.",
                    cit,
                )

    # Bank account & transaction links + Call-near-transaction analytical edges
    cdr_dt_list = [c for c in cdrs if c.call_datetime is not None and c.calling_number]
    for bank in banks[:1000]:
        bcit, _ = cite_bank(bank, file_map)
        acct = bank.account_number or "UNSPECIFIED_ACCOUNT"
        acct_id = f"bank:{acct}"
        _add_node(acct_id, "bank_account", acct, "Bank Account", bcit)

        amt = bank.debit_amount or bank.credit_amount
        direction = "DR" if bank.debit_amount is not None else "CR"
        txn_label = f"{direction} INR {amt if amt is not None else '0.00'}"
        txn_id = f"txn:{bank.id}"
        _add_node(
            txn_id,
            "transaction",
            txn_label,
            sanitize_untrusted_evidence_text(bank.narration, max_len=45).cleaned_text or "Transaction",
            bcit,
        )
        _add_edge(
            acct_id,
            txn_id,
            "BANK_TXN",
            "direct_evidence",
            bank.payment_mode or "Transaction",
            "Direct financial transaction from parsed bank statement.",
            bcit,
        )

        # Analytical temporal edge if transaction occurred within 30m after a CDR call
        if bank.transaction_date is not None:
            t_dt = bank.transaction_date
            if t_dt.tzinfo is None:
                t_dt = t_dt.replace(tzinfo=timezone.utc)
            for cdr in cdr_dt_list[:300]:
                c_dt = cdr.call_datetime
                assert c_dt is not None
                if c_dt.tzinfo is None:
                    c_dt = c_dt.replace(tzinfo=timezone.utc)
                delta = int((t_dt - c_dt).total_seconds())
                if 0 <= delta <= 1800:
                    ccit, _ = cite_cdr(cdr, file_map, classification="analytical_indicator")
                    _add_edge(
                        f"phone:{cdr.calling_number}",
                        txn_id,
                        "CALL_NEAR_TXN",
                        "analytical_indicator",
                        f"Call {delta // 60}m before TXN",
                        "Analytical indicator: transaction occurred shortly after call; does not prove direct transfer causation.",
                        ccit,
                    )
                    break

    # Registered indicators (keep name indicators explicitly isolated/ambiguous — never merge without evidence)
    for ind in indicators:
        val_clean = sanitize_untrusted_evidence_text(ind.raw_value, max_len=80).cleaned_text
        ind_cit = SourceCitationItem(
            record_type="indicator",
            record_id=str(ind.id),
            filename=ind.source_type,
            raw_reference=ind.source_reference,
            fact_classification=(
                "ambiguous_identity" if ind.indicator_type == "name" else "analytical_indicator"
            ),
            excerpt=f"{ind.indicator_type.upper()}: {val_clean}",
        )
        if ind.indicator_type == "name":
            nid = f"person:ind:{ind.id}"
            amb = (
                "Ambiguity warning: Name indicator is non-unique; do not equate to a phone or account without CAF/KYC proof."
            )
            _add_node(nid, "person", val_clean, "Registered Name (Unverified)", ind_cit, amb)
            ambiguity_notices.append(
                f"Registered name '{val_clean}' ({ind.source_reference}) kept separate until corroborated by CAF/KYC."
            )
        elif ind.indicator_type == "phone":
            _add_node(f"phone:{ind.normalized_value}", "phone", ind.normalized_value, "MSISDN", ind_cit)
        elif ind.indicator_type == "imei":
            _add_node(f"imei:{ind.normalized_value}", "imei", ind.normalized_value, "IMEI", ind_cit)
        elif ind.indicator_type == "ip_address":
            _add_node(f"ip:{ind.normalized_value}", "ip_address", ind.normalized_value, "IP Address", ind_cit)
        elif ind.indicator_type == "bank_account":
            _add_node(f"bank:{ind.normalized_value}", "bank_account", ind.normalized_value, "Bank Account", ind_cit)

    # Filter edges first, then preserve connected + filtered nodes
    filtered_edges: list[GraphEdgeItem] = []
    connected_node_ids: set[str] = set()
    clean_search = search_query.strip().lower() if search_query else ""

    for idx, ((u, v, etype), agg) in enumerate(
        sorted(edge_agg.items(), key=lambda kv: (-kv[1]["weight"], kv[0]))
    ):
        if agg["weight"] < min_weight:
            continue
        if classification_filter and classification_filter != "all" and agg["classification"] != classification_filter:
            continue

        u_meta = node_meta[u]
        v_meta = node_meta[v]
        if node_types and (u_meta["node_type"] not in node_types or v_meta["node_type"] not in node_types):
            continue
        if clean_search and clean_search not in u_meta["label"].lower() and clean_search not in v_meta["label"].lower():
            continue

        filtered_edges.append(
            GraphEdgeItem(
                id=f"edge-{idx}-{etype.lower()}",
                source=u,
                target=v,
                edge_type=etype,
                classification=agg["classification"],
                weight=agg["weight"],
                directed=bool(agg.get("directed", True)),
                label=f"{agg['label']} ({agg['weight']})" if agg["weight"] > 1 else agg["label"],
                confidence_note=agg["confidence_note"],
                supporting_sources=agg["sources"],
            )
        )
        connected_node_ids.add(u)
        connected_node_ids.add(v)

    # Also keep standalone matching nodes (e.g., ambiguous name indicators when node type allows)
    candidate_nodes: list[str] = []
    for nid, meta in node_meta.items():
        if node_types and meta["node_type"] not in node_types:
            continue
        if clean_search and nid not in connected_node_ids and clean_search not in meta["label"].lower():
            continue
        if nid in connected_node_ids or meta["node_type"] == "person" or len(filtered_edges) == 0:
            candidate_nodes.append(nid)

    # Deterministic spring layout over filtered subgraph
    subgraph = graph.subgraph(candidate_nodes)
    if len(subgraph.nodes) > 0:
        pos = nx.spring_layout(subgraph, seed=42, k=1.35, iterations=80)
    else:
        pos = {}

    nodes_out: list[GraphNodeItem] = []
    for nid in candidate_nodes:
        meta = node_meta[nid]
        raw_x, raw_y = pos.get(nid, (0.0, 0.0))
        norm_x = round((float(raw_x) + 1.0) * 440.0 + 60.0, 1)
        norm_y = round((float(raw_y) + 1.0) * 240.0 + 60.0, 1)
        deg = sum(1 for e in filtered_edges if e.source == nid or e.target == nid)
        nodes_out.append(
            GraphNodeItem(
                id=nid,
                node_type=meta["node_type"],
                label=meta["label"],
                subtitle=meta["subtitle"],
                degree=deg,
                x=norm_x,
                y=norm_y,
                ambiguity_warning=meta["ambiguity_warning"],
                source_records=meta["sources"],
            )
        )

    missing_notice = None
    if not nodes_out:
        missing_notice = (
            "No parsed CDR, IPDR, CAF, Bank records, or registered indicators are available yet to construct a graph for this case."
        )

    append_audit_log(
        db,
        actor_id=officer.id,
        actor_username=officer.username,
        actor_role=officer.role,
        action="RELATIONSHIP_GRAPH_VIEWED",
        resource_type="case",
        resource_id=str(case.id),
        case_id=case.id,
        outcome="success",
        details={"nodes": len(nodes_out), "edges": len(filtered_edges)},
    )
    db.commit()

    return RelationshipGraphResponse(
        case_id=case.id,
        crime_number=case.crime_number,
        total_nodes=len(nodes_out),
        total_edges=len(filtered_edges),
        nodes=nodes_out,
        edges=filtered_edges,
        ambiguity_notices=ambiguity_notices,
        missing_data_notice=missing_notice,
    )
