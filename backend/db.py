"""SQLite persistence layer for SpotWise location analyses and report history."""

import json
import os
import sqlite3
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

DEFAULT_DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "spotwise.db")


def get_connection(db_path: str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def init_db(db_path: str = DEFAULT_DB_PATH) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
    with get_connection(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS analyses (
                id TEXT PRIMARY KEY,
                business_type TEXT NOT NULL,
                business_label TEXT NOT NULL,
                target_area TEXT NOT NULL,
                resolved_area TEXT NOT NULL,
                radius_m INTEGER NOT NULL,
                budget REAL NOT NULL,
                currency TEXT NOT NULL,
                target_customer TEXT NOT NULL,
                latitude REAL NOT NULL,
                longitude REAL NOT NULL,
                demand_score REAL NOT NULL,
                competition_score REAL NOT NULL,
                competition_intensity REAL NOT NULL,
                budget_score REAL NOT NULL,
                trend_score REAL NOT NULL,
                success_probability REAL NOT NULL,
                verdict TEXT NOT NULL,
                data_source TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_analyses_created_at
            ON analyses (created_at DESC)
            """
        )
        conn.commit()


def save_analysis(record: Dict[str, Any], db_path: str = DEFAULT_DB_PATH) -> Dict[str, Any]:
    created_at = record.get("createdAt") or datetime.now(timezone.utc).isoformat()
    record_to_store = dict(record)
    record_to_store["createdAt"] = created_at
    payload_json = json.dumps(record_to_store)

    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO analyses (
                id, business_type, business_label, target_area, resolved_area,
                radius_m, budget, currency, target_customer,
                latitude, longitude, demand_score, competition_score,
                competition_intensity, budget_score, trend_score,
                success_probability, verdict, data_source, payload_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record_to_store["id"],
                record_to_store["businessType"],
                record_to_store["businessLabel"],
                record_to_store["targetArea"],
                record_to_store["resolvedArea"],
                int(record_to_store["radiusM"]),
                float(record_to_store["budget"]),
                record_to_store["currency"],
                record_to_store["targetCustomer"],
                float(record_to_store["coordinates"]["lat"]),
                float(record_to_store["coordinates"]["lon"]),
                float(record_to_store["scores"]["demandScore"]),
                float(record_to_store["scores"]["competitionScore"]),
                float(record_to_store["scores"]["competitionIntensity"]),
                float(record_to_store["scores"]["budgetScore"]),
                float(record_to_store["scores"]["trendScore"]),
                float(record_to_store["scores"]["successProbability"]),
                record_to_store["verdict"],
                record_to_store["dataSource"],
                payload_json,
                created_at,
            ),
        )
        conn.commit()
    return record_to_store


def list_analyses(
    search: str = "",
    business_type: str = "",
    limit: int = 50,
    db_path: str = DEFAULT_DB_PATH,
) -> List[Dict[str, Any]]:
    query = """
        SELECT
            id, business_type, business_label, target_area, resolved_area,
            radius_m, budget, currency, target_customer,
            latitude, longitude, demand_score, competition_score,
            competition_intensity, budget_score, trend_score,
            success_probability, verdict, data_source, created_at
        FROM analyses
        WHERE 1=1
    """
    params: List[Any] = []
    if search.strip():
        like = f"%{search.strip()}%"
        query += " AND (target_area LIKE ? OR resolved_area LIKE ? OR business_label LIKE ? OR target_customer LIKE ?)"
        params.extend([like, like, like, like])
    if business_type.strip() and business_type.strip().lower() != "all":
        query += " AND business_type = ?"
        params.append(business_type.strip())
    query += " ORDER BY created_at DESC LIMIT ?"
    params.append(max(1, min(int(limit), 200)))

    with get_connection(db_path) as conn:
        rows = conn.execute(query, params).fetchall()

    return [
        {
            "id": row["id"],
            "businessType": row["business_type"],
            "businessLabel": row["business_label"],
            "targetArea": row["target_area"],
            "resolvedArea": row["resolved_area"],
            "radiusM": row["radius_m"],
            "budget": row["budget"],
            "currency": row["currency"],
            "targetCustomer": row["target_customer"],
            "coordinates": {"lat": row["latitude"], "lon": row["longitude"]},
            "scores": {
                "demandScore": row["demand_score"],
                "competitionScore": row["competition_score"],
                "competitionIntensity": row["competition_intensity"],
                "budgetScore": row["budget_score"],
                "trendScore": row["trend_score"],
                "successProbability": row["success_probability"],
            },
            "verdict": row["verdict"],
            "dataSource": row["data_source"],
            "createdAt": row["created_at"],
        }
        for row in rows
    ]


def get_analysis(analysis_id: str, db_path: str = DEFAULT_DB_PATH) -> Optional[Dict[str, Any]]:
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT payload_json FROM analyses WHERE id = ?",
            (analysis_id,),
        ).fetchone()
    if not row:
        return None
    return json.loads(row["payload_json"])


def delete_analysis(analysis_id: str, db_path: str = DEFAULT_DB_PATH) -> bool:
    with get_connection(db_path) as conn:
        cursor = conn.execute("DELETE FROM analyses WHERE id = ?", (analysis_id,))
        conn.commit()
        return cursor.rowcount > 0
