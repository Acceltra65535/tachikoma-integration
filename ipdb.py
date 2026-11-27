import ipaddress
import json
import os
import sqlite3
import sys
import time
from dataclasses import dataclass
from typing import Optional

META_FIELDS = (
    "country",
    "country_code",
    "continent",
    "continent_code",
    "asn",
    "as_name",
    "as_domain",
)

SCHEMA = """
CREATE TABLE meta (
    id INTEGER PRIMARY KEY,
    country TEXT, country_code TEXT, continent TEXT, continent_code TEXT,
    asn TEXT, as_name TEXT, as_domain TEXT
);
CREATE TABLE v4 (
    start INTEGER PRIMARY KEY,
    prefixlen INTEGER NOT NULL,
    meta_id INTEGER NOT NULL
);
CREATE TABLE v6 (
    start BLOB PRIMARY KEY,
    prefixlen INTEGER NOT NULL,
    meta_id INTEGER NOT NULL
) WITHOUT ROWID;
CREATE TABLE info (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


@dataclass(frozen=True)
class IPRecord:
    network: str
    country: str
    country_code: str
    continent: str
    continent_code: str
    asn: Optional[str]
    as_name: Optional[str]
    as_domain: Optional[str]


def _check_no_overlap(conn, table, bits, to_int):
    prev_end = -1
    prev_start = None
    for start, prefixlen in conn.execute(f"SELECT start, prefixlen FROM {table} ORDER BY start"):
        s = to_int(start)
        if s <= prev_end:
            raise ValueError(f"overlapping networks in {table}: {prev_start!r} and {start!r}")
        prev_end = s + (1 << (bits - prefixlen)) - 1
        prev_start = start


def build(json_path, db_path):
    tmp_path = db_path + ".tmp"
    if os.path.exists(tmp_path):
        os.remove(tmp_path)

    conn = sqlite3.connect(tmp_path)
    try:
        conn.executescript("PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;" + SCHEMA)
        meta_ids = {}
        counts = {4: 0, 6: 0}
        with open(json_path, encoding="utf-8") as f:
            for lineno, line in enumerate(f, 1):
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                    net = ipaddress.ip_network(row["network"])
                except (ValueError, KeyError) as e:
                    raise ValueError(f"{json_path}:{lineno}: {e}") from e

                country_code = row.get("country_code")
                if not isinstance(country_code, str) or not country_code.strip():
                    raise ValueError(
                        f"{json_path}:{lineno}: country_code must be a non-empty string"
                    )

                meta = tuple(row.get(k) for k in META_FIELDS)
                meta_id = meta_ids.get(meta)
                if meta_id is None:
                    meta_id = len(meta_ids) + 1
                    meta_ids[meta] = meta_id
                    conn.execute("INSERT INTO meta VALUES (?,?,?,?,?,?,?,?)", (meta_id, *meta))

                if net.version == 4:
                    conn.execute(
                        "INSERT INTO v4 VALUES (?,?,?)",
                        (int(net.network_address), net.prefixlen, meta_id),
                    )
                else:
                    conn.execute(
                        "INSERT INTO v6 VALUES (?,?,?)",
                        (net.network_address.packed, net.prefixlen, meta_id),
                    )
                counts[net.version] += 1

        _check_no_overlap(conn, "v4", 32, lambda s: s)
        _check_no_overlap(conn, "v6", 128, lambda s: int.from_bytes(s, "big"))

        info = {
            "source": os.path.basename(json_path),
            "source_mtime": time.strftime("%Y-%m-%d", time.gmtime(os.path.getmtime(json_path))),
            "built_at": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()),
            "v4_networks": str(counts[4]),
            "v6_networks": str(counts[6]),
        }
        conn.executemany("INSERT INTO info VALUES (?,?)", info.items())
        conn.commit()
    except BaseException:
        conn.close()
        os.remove(tmp_path)
        raise
    conn.close()
    os.replace(tmp_path, db_path)
    return counts


def parse_ip(text):
    """Parse user input into an IPv4Address/IPv6Address, or return None.

    Accepts surrounding whitespace, [brackets] around IPv6 and a %zone suffix.
    """
    text = text.strip()
    if text.startswith("[") and text.endswith("]"):
        text = text[1:-1]
    text = text.split("%", 1)[0]
    try:
        return ipaddress.ip_address(text)
    except ValueError:
        return None


class IPDatabase:
    def __init__(self, db_path):
        if not os.path.exists(db_path):
            raise FileNotFoundError(
                f"{db_path} not found; build it first: python ipdb.py ipinfo_lite.json {db_path}"
            )
        # Read-only: a rebuild replaces the file via os.replace, never writes in place.
        self.conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        self.conn.execute("PRAGMA mmap_size=268435456")
        self.info = dict(self.conn.execute("SELECT key, value FROM info"))

    def lookup(self, ip):
        """Return the IPRecord for an ip_address, or None if it isn't in the data."""
        if ip.version == 6 and ip.ipv4_mapped is not None:
            ip = ip.ipv4_mapped

        if ip.version == 4:
            table, key, bits = "v4", int(ip), 32
        else:
            table, key, bits = "v6", ip.packed, 128

        row = self.conn.execute(
            f"SELECT n.start, n.prefixlen, {', '.join('m.' + k for k in META_FIELDS)} "
            f"FROM {table} n JOIN meta m ON m.id = n.meta_id "
            "WHERE n.start <= ? ORDER BY n.start DESC LIMIT 1",
            (key,),
        ).fetchone()
        if row is None:
            return None

        start, prefixlen, *meta = row
        start_int = start if ip.version == 4 else int.from_bytes(start, "big")
        if int(ip) >> (bits - prefixlen) != start_int >> (bits - prefixlen):
            return None

        # Don't use ip_network() here: it would turn a small IPv6 int into an IPv4 network.
        network_cls = ipaddress.IPv4Network if ip.version == 4 else ipaddress.IPv6Network
        return IPRecord(str(network_cls((start_int, prefixlen))), *meta)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: python ipdb.py <ipinfo_lite.json> <output.db>")
    t = time.time()
    counts = build(sys.argv[1], sys.argv[2])
    print(f"built {sys.argv[2]}: {counts[4]} IPv4 + {counts[6]} IPv6 networks in {time.time() - t:.0f}s")
