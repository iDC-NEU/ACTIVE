#!/usr/bin/env python3
"""Encode Caselaw court locations as two-dimensional vectors.

The script keeps only documents whose multi-vector count equals one, preserving
the same reindexing rule as the Caselaw single-vector subset. It writes either
fvecs records ([int32 dim=2][float32 x][float32 y]) or raw float32 pairs.

No network access or third-party Python package is required.
Compatible with Python 3.6+.
"""

from __future__ import print_function

import argparse
import array
import collections
import csv
import json
import math
import os
import re
import struct
import sys


EARTH_RADIUS_KM = 6371.0088
PROJECTION_CENTER_LAT = 38.0
PROJECTION_CENTER_LON = -98.0

# Approximate geographic centers. These are representative points for spatial
# encoding, not official court addresses.
REGION_CENTERS = {
    "AL": (32.8067, -86.7911), "AK": (61.3707, -152.4044),
    "AZ": (33.7298, -111.4312), "AR": (34.9697, -92.3731),
    "CA": (36.1162, -119.6816), "CO": (39.0598, -105.3111),
    "CT": (41.5978, -72.7554), "DE": (39.3185, -75.5071),
    "DC": (38.9072, -77.0369), "FL": (27.7663, -81.6868),
    "GA": (33.0406, -83.6431), "HI": (21.0943, -157.4983),
    "ID": (44.2405, -114.4788), "IL": (40.3495, -88.9861),
    "IN": (39.8494, -86.2583), "IA": (42.0115, -93.2105),
    "KS": (38.5266, -96.7265), "KY": (37.6681, -84.6701),
    "LA": (31.1695, -91.8678), "ME": (44.6939, -69.3819),
    "MD": (39.0639, -76.8021), "MA": (42.2302, -71.5301),
    "MI": (43.3266, -84.5361), "MN": (45.6945, -93.9002),
    "MS": (32.7416, -89.6787), "MO": (38.4561, -92.2884),
    "MT": (46.9219, -110.4544), "NE": (41.1254, -98.2681),
    "NV": (38.3135, -117.0554), "NH": (43.4525, -71.5639),
    "NJ": (40.2989, -74.5210), "NM": (34.8405, -106.2485),
    "NY": (42.1657, -74.9481), "NC": (35.6301, -79.8064),
    "ND": (47.5289, -99.7840), "OH": (40.3888, -82.7649),
    "OK": (35.5653, -96.9289), "OR": (44.5720, -122.0709),
    "PA": (40.5908, -77.2098), "RI": (41.6809, -71.5118),
    "SC": (33.8569, -80.9450), "SD": (44.2998, -99.4388),
    "TN": (35.7478, -86.6923), "TX": (31.0545, -97.5635),
    "UT": (40.1500, -111.8624), "VT": (44.0459, -72.7107),
    "VA": (37.7693, -78.1700), "WA": (47.4009, -121.4905),
    "WV": (38.4912, -80.9545), "WI": (44.2685, -89.6165),
    "WY": (42.7560, -107.3025),
    "PR": (18.2208, -66.5901), "GU": (13.4443, 144.7937),
    "VI": (18.3358, -64.8963), "AS": (-14.2710, -170.1322),
    "MP": (15.0979, 145.6739),
}

STATE_NAMES = {
    "ALABAMA": "AL", "ALASKA": "AK", "ARIZONA": "AZ",
    "ARKANSAS": "AR", "CALIFORNIA": "CA", "COLORADO": "CO",
    "CONNECTICUT": "CT", "DELAWARE": "DE", "DISTRICT OF COLUMBIA": "DC",
    "FLORIDA": "FL", "GEORGIA": "GA", "HAWAII": "HI", "IDAHO": "ID",
    "ILLINOIS": "IL", "INDIANA": "IN", "IOWA": "IA", "KANSAS": "KS",
    "KENTUCKY": "KY", "LOUISIANA": "LA", "MAINE": "ME",
    "MARYLAND": "MD", "MASSACHUSETTS": "MA", "MICHIGAN": "MI",
    "MINNESOTA": "MN", "MISSISSIPPI": "MS", "MISSOURI": "MO",
    "MONTANA": "MT", "NEBRASKA": "NE", "NEVADA": "NV",
    "NEW HAMPSHIRE": "NH", "NEW JERSEY": "NJ", "NEW MEXICO": "NM",
    "NEW YORK": "NY", "NORTH CAROLINA": "NC", "NORTH DAKOTA": "ND",
    "OHIO": "OH", "OKLAHOMA": "OK", "OREGON": "OR",
    "PENNSYLVANIA": "PA", "RHODE ISLAND": "RI",
    "SOUTH CAROLINA": "SC", "SOUTH DAKOTA": "SD", "TENNESSEE": "TN",
    "TEXAS": "TX", "UTAH": "UT", "VERMONT": "VT", "VIRGINIA": "VA",
    "WASHINGTON": "WA", "WEST VIRGINIA": "WV", "WISCONSIN": "WI",
    "WYOMING": "WY", "PUERTO RICO": "PR", "GUAM": "GU",
    "VIRGIN ISLANDS": "VI", "AMERICAN SAMOA": "AS",
    "NORTHERN MARIANA ISLANDS": "MP",
}

CIRCUIT_STATES = {
    "1": ["ME", "MA", "NH", "PR", "RI"],
    "2": ["CT", "NY", "VT"],
    "3": ["DE", "NJ", "PA", "VI"],
    "4": ["MD", "NC", "SC", "VA", "WV"],
    "5": ["LA", "MS", "TX"],
    "6": ["KY", "MI", "OH", "TN"],
    "7": ["IL", "IN", "WI"],
    "8": ["AR", "IA", "MN", "MO", "NE", "ND", "SD"],
    "9": ["AK", "AZ", "CA", "HI", "ID", "MT", "NV", "OR", "WA", "GU", "MP"],
    "10": ["CO", "KS", "NM", "OK", "UT", "WY"],
    "11": ["AL", "FL", "GA"],
    "DC": ["DC"],
}

ORDINAL_TO_CIRCUIT = {
    "FIRST": "1", "1ST": "1", "SECOND": "2", "2ND": "2",
    "THIRD": "3", "3RD": "3", "FOURTH": "4", "4TH": "4",
    "FIFTH": "5", "5TH": "5", "SIXTH": "6", "6TH": "6",
    "SEVENTH": "7", "7TH": "7", "EIGHTH": "8", "8TH": "8",
    "NINTH": "9", "9TH": "9", "TENTH": "10", "10TH": "10",
    "ELEVENTH": "11", "11TH": "11",
}


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--root", default="/mnt/nvme3/wz/dataset/caselaw_multivector"
    )
    parser.add_argument(
        "--output-dir", default="/mnt/nvme3/wz/dataset/caselaw_court_geo_2d"
    )
    parser.add_argument("--format", choices=("fvecs", "raw"), default="fvecs")
    parser.add_argument("--scale-km", type=float, default=5000.0)
    parser.add_argument(
        "--court-overrides",
        help="Optional CSV: court_full_name,latitude,longitude",
    )
    parser.add_argument(
        "--write-audit",
        action="store_true",
        help="Write a large per-document CSV explaining every resolved coordinate",
    )
    return parser.parse_args()


def vector_counts(path):
    with open(path, "rb") as stream:
        header = stream.read(12)
        if len(header) != 12:
            raise RuntimeError("Invalid embedding header: {}".format(path))
        document_count, dimension, total_vectors = struct.unpack("<III", header)
        emitted = 0
        while emitted < document_count:
            amount = min(1000000, document_count - emitted)
            raw = stream.read(amount * 4)
            if len(raw) != amount * 4:
                raise RuntimeError("Truncated vector-count table: {}".format(path))
            values = array.array("I")
            values.frombytes(raw)
            if sys.byteorder != "little":
                values.byteswap()
            for value in values:
                yield value
            emitted += amount


def mean_latlon(codes):
    # Average on the unit sphere to handle longitude wrapping.
    xyz = [0.0, 0.0, 0.0]
    valid = 0
    for code in codes:
        if code not in REGION_CENTERS:
            continue
        lat, lon = REGION_CENTERS[code]
        lat_r = math.radians(lat)
        lon_r = math.radians(lon)
        xyz[0] += math.cos(lat_r) * math.cos(lon_r)
        xyz[1] += math.cos(lat_r) * math.sin(lon_r)
        xyz[2] += math.sin(lat_r)
        valid += 1
    if not valid:
        return None
    lon = math.degrees(math.atan2(xyz[1], xyz[0]))
    hyp = math.sqrt(xyz[0] * xyz[0] + xyz[1] * xyz[1])
    lat = math.degrees(math.atan2(xyz[2], hyp))
    return lat, lon


def latlon_to_xy(latitude, longitude, scale_km):
    center_lat = math.radians(PROJECTION_CENTER_LAT)
    delta_lat = math.radians(latitude - PROJECTION_CENTER_LAT)
    delta_lon_degrees = (longitude - PROJECTION_CENTER_LON + 180.0) % 360.0 - 180.0
    delta_lon = math.radians(delta_lon_degrees)
    x_km = EARTH_RADIUS_KM * delta_lon * math.cos(center_lat)
    y_km = EARTH_RADIUS_KM * delta_lat
    return x_km / scale_km, y_km / scale_km


def load_overrides(path):
    overrides = {}
    if not path:
        return overrides
    with open(path, "r", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        required = set(["court_full_name", "latitude", "longitude"])
        if not required.issubset(set(reader.fieldnames or [])):
            raise ValueError("Override CSV must contain court_full_name,latitude,longitude")
        for row in reader:
            name = row["court_full_name"].strip()
            overrides[name] = (float(row["latitude"]), float(row["longitude"]))
    return overrides


def jurisdiction_code(value):
    text = (value or "").strip()
    upper = text.upper()
    if upper in ("USA, FEDERAL", "US, FEDERAL", "FEDERAL"):
        return "FEDERAL"
    if upper.startswith("MULTIPLE STATES") or len(text) > 80:
        return None
    match = re.search(r",\s*([A-Z]{2})\s*$", upper)
    if match and match.group(1) in REGION_CENTERS:
        return match.group(1)
    if upper in STATE_NAMES:
        return STATE_NAMES[upper]
    return None


def state_from_court_name(name):
    upper = " " + (name or "").upper() + " "
    # Long names first prevents "VIRGINIA" matching "WEST VIRGINIA".
    for state_name in sorted(STATE_NAMES, key=len, reverse=True):
        if re.search(r"\b{}\b".format(re.escape(state_name)), upper):
            return STATE_NAMES[state_name]
    return None


def circuit_from_court_name(name):
    upper = (name or "").upper()
    if "FEDERAL CIRCUIT" in upper:
        return "FEDERAL"
    if "DISTRICT OF COLUMBIA CIRCUIT" in upper or "D.C. CIRCUIT" in upper:
        return "DC"
    for ordinal, circuit in ORDINAL_TO_CIRCUIT.items():
        if re.search(r"\b{}\s+CIRCUIT\b".format(ordinal), upper):
            return circuit
    return None


def is_national_court(name):
    upper = (name or "").upper()
    patterns = (
        "SUPREME COURT OF THE UNITED STATES",
        "UNITED STATES SUPREME COURT",
        "FEDERAL CIRCUIT",
        "COURT OF FEDERAL CLAIMS",
        "UNITED STATES TAX COURT",
    )
    return any(pattern in upper for pattern in patterns)


def resolve_location(jurisdiction, court_name, overrides):
    if court_name in overrides:
        lat, lon = overrides[court_name]
        return lat, lon, "court_override", True

    code = jurisdiction_code(jurisdiction)

    # A normal state/territory jurisdiction is the most reliable signal.
    if code in REGION_CENTERS:
        lat, lon = REGION_CENTERS[code]
        return lat, lon, "jurisdiction_{}".format(code), True

    # Federal jurisdiction is refined using the complete court name.
    if code == "FEDERAL":
        state = state_from_court_name(court_name)
        if state in REGION_CENTERS:
            lat, lon = REGION_CENTERS[state]
            return lat, lon, "federal_name_state_{}".format(state), True

        circuit = circuit_from_court_name(court_name)
        if circuit in CIRCUIT_STATES:
            location = mean_latlon(CIRCUIT_STATES[circuit])
            return location[0], location[1], "federal_circuit_{}".format(circuit), True

        if circuit == "FEDERAL" or is_national_court(court_name):
            return PROJECTION_CENTER_LAT, PROJECTION_CENTER_LON, "federal_national", True

        return PROJECTION_CENTER_LAT, PROJECTION_CENTER_LON, "federal_unresolved", False

    # Dirty jurisdiction values may still be recoverable from the court name.
    state = state_from_court_name(court_name)
    if state in REGION_CENTERS:
        lat, lon = REGION_CENTERS[state]
        return lat, lon, "name_state_{}".format(state), True

    return PROJECTION_CENTER_LAT, PROJECTION_CENTER_LON, "unknown", False


def write_vector(stream, x, y, output_format):
    if output_format == "fvecs":
        stream.write(struct.pack("<iff", 2, x, y))
    else:
        stream.write(struct.pack("<ff", x, y))


def encode_split(args, split, overrides):
    metadata_path = os.path.join(args.root, "caselaw_{}_metadata.jsonl".format(split))
    embedding_path = os.path.join(args.root, "caselaw_{}_embeddings.bin".format(split))
    extension = "fvecs" if args.format == "fvecs" else "f32"
    vector_path = os.path.join(args.output_dir, "{}_court_geo_2d.{}".format(split, extension))
    validity_path = os.path.join(args.output_dir, "{}_court_geo_2d_valid.u8".format(split))
    audit_path = os.path.join(args.output_dir, "{}_court_geo_2d_audit.csv".format(split))

    methods = collections.Counter()
    scanned = 0
    selected = 0
    resolved = 0
    counts = vector_counts(embedding_path)

    audit_stream = None
    audit_writer = None
    if args.write_audit:
        audit_stream = open(audit_path, "w", encoding="utf-8", newline="")
        audit_writer = csv.writer(audit_stream)
        audit_writer.writerow([
            "single_vector_id", "doc_id", "case_id", "court_jurisdiction",
            "court_full_name", "latitude", "longitude", "x", "y",
            "resolution_method", "resolved",
        ])

    try:
        with open(metadata_path, "r", encoding="utf-8") as metadata, open(
            vector_path, "wb"
        ) as vectors, open(validity_path, "wb") as validity:
            for line_number, line in enumerate(metadata, 1):
                if not line.strip():
                    continue
                try:
                    count = next(counts)
                except StopIteration:
                    raise RuntimeError("Metadata has more rows than embeddings")
                record = json.loads(line)
                scanned += 1
                if count != 1:
                    continue

                jurisdiction = record.get("court_jurisdiction") or ""
                court_name = record.get("court_full_name") or ""
                lat, lon, method, valid = resolve_location(
                    jurisdiction, court_name, overrides
                )
                x, y = latlon_to_xy(lat, lon, args.scale_km)
                write_vector(vectors, x, y, args.format)
                validity.write(struct.pack("B", int(valid)))
                methods[method] += 1
                if valid:
                    resolved += 1

                if audit_writer is not None:
                    audit_writer.writerow([
                        selected,
                        record.get("doc_id", scanned - 1),
                        record.get("case_id", ""),
                        jurisdiction,
                        court_name,
                        "{:.7f}".format(lat),
                        "{:.7f}".format(lon),
                        "{:.8f}".format(x),
                        "{:.8f}".format(y),
                        method,
                        int(valid),
                    ])
                selected += 1

        try:
            next(counts)
            raise RuntimeError("Embeddings have more documents than metadata")
        except StopIteration:
            pass
    finally:
        if audit_stream is not None:
            audit_stream.close()

    return {
        "split": split,
        "scanned": scanned,
        "selected": selected,
        "resolved": resolved,
        "unresolved": selected - resolved,
        "resolution_rate": float(resolved) / selected if selected else 0.0,
        "methods": dict(methods),
        "vector_path": vector_path,
        "validity_path": validity_path,
        "audit_path": audit_path if args.write_audit else None,
    }


def main():
    args = parse_args()
    if args.scale_km <= 0:
        raise SystemExit("--scale-km must be positive")
    if not os.path.isdir(args.output_dir):
        os.makedirs(args.output_dir)

    overrides = load_overrides(args.court_overrides)
    results = []
    for split in ("base", "query"):
        result = encode_split(args, split, overrides)
        results.append(result)
        print(
            "{}: scanned={:,}, selected={:,}, resolved={:,}, unresolved={:,}, rate={:.4%}".format(
                split,
                result["scanned"],
                result["selected"],
                result["resolved"],
                result["unresolved"],
                result["resolution_rate"],
            )
        )
        print("vectors: {}".format(result["vector_path"]))

    manifest = {
        "dimension": 2,
        "dtype": "little-endian float32",
        "format": args.format,
        "projection": "US-centered equirectangular approximation",
        "projection_center_lat": PROJECTION_CENTER_LAT,
        "projection_center_lon": PROJECTION_CENTER_LON,
        "scale_km": args.scale_km,
        "unresolved_coordinate": [0.0, 0.0],
        "results": results,
    }
    manifest_path = os.path.join(args.output_dir, "court_geo_2d_manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as stream:
        json.dump(manifest, stream, ensure_ascii=False, indent=2, sort_keys=True)
        stream.write("\n")
    print("manifest: {}".format(manifest_path))


if __name__ == "__main__":
    main()
