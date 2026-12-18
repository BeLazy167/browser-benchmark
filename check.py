#!/usr/bin/env python3
"""Decide which tasks a run passed, from the tool's answers and the site's own record of requests.

    python3 check.py --expected run.json --log log.json --answers out/answers.json

A task passes only when the answer matches the value the site made for this run. The form and dialog tasks also
need the POST to have reached the site with the right body. The screenshot task needs the right colour at the
centre of each quarter of the image, which takes real layout and paint.
"""
import argparse
import json
import struct
import zlib

ORDER_BODY = {"name": "Ada Lovelace", "email": "ada@example.com", "size": "m", "gift": True, "shipping": "express"}
TASKS = ["read", "navigate", "form", "wait", "dialog", "screenshot", "embed"]


def png_pixels(path):
    """Decode an 8-bit RGB or RGBA PNG without interlacing. Returns (width, height, rows of byte tuples)."""
    data = open(path, "rb").read()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG file")
    at, idat, head = 8, b"", None
    while at < len(data):
        size, kind = struct.unpack(">I4s", data[at:at + 8])
        body = data[at + 8:at + 8 + size]
        if kind == b"IHDR":
            head = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            idat += body
        at += 12 + size
    width, height, depth, colour, _, _, interlace = head
    if depth != 8 or colour not in (2, 6) or interlace:
        raise ValueError(f"unsupported PNG: depth {depth}, colour type {colour}, interlace {interlace}")
    n = 3 if colour == 2 else 4
    raw, stride, rows, prev = zlib.decompress(idat), width * n, [], bytearray(width * n)
    for y in range(height):
        f, line = raw[y * (stride + 1)], bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        for i in range(stride):
            a = line[i - n] if i >= n else 0
            b, c = prev[i], (prev[i - n] if i >= n else 0)
            if f == 1:
                line[i] = (line[i] + a) & 255
            elif f == 2:
                line[i] = (line[i] + b) & 255
            elif f == 3:
                line[i] = (line[i] + (a + b) // 2) & 255
            elif f == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        rows.append(line)
        prev = line
    return width, height, n, rows


def screenshot_ok(path, colours):
    """True when the centre of each quarter has that quarter's colour, within 12 per channel."""
    try:
        width, height, n, rows = png_pixels(path)
    except (OSError, ValueError, struct.error, zlib.error, TypeError) as error:
        return False, str(error)
    for i, colour in enumerate(colours):
        x, y = (width // 4) * (1 + 2 * (i % 2)), (height // 4) * (1 + 2 * (i // 2))
        got = tuple(rows[y][x * n:x * n + 3])
        want = tuple(int(colour[k:k + 2], 16) for k in (1, 3, 5))
        if any(abs(g - w) > 12 for g, w in zip(got, want)):
            return False, f"quarter {i}: got {got}, want {want}"
    return True, f"{width}x{height}"


def check(expected, log, answers):
    posted = lambda path: [e["body"] for e in log if e["method"] == "POST" and e["path"] == path]
    got = lambda path: any(e["method"] == "GET" and e["path"].split("?")[0] == path for e in log)
    shot, shot_note = (False, "no file") if not answers.get("screenshot_file") else screenshot_ok(answers["screenshot_file"], expected["colours"])
    return {
        "read": answers.get("read_price") == expected["bracket_price"],
        # The changelog is a client-side route: a click fetches /api/version, and the page is never requested from the site.
        "navigate": answers.get("navigate_release") == expected["version"] and got("/docs") and got("/api/version") and not got("/docs/changelog"),
        "form": answers.get("form_order") == expected["order"] and ORDER_BODY in posted("/api/order"),
        "wait": answers.get("wait_last_item") == expected["items"][-1],
        "dialog": answers.get("dialog_result") == "accepted" and {"code": expected["code"]} in posted("/api/confirm"),
        "screenshot": shot,
        "embed": answers.get("embed_frame") == expected["frame"] and answers.get("embed_shadow") == expected["shadow"],
        "_notes": {"screenshot": shot_note, "embed_frame": answers.get("embed_frame") == expected["frame"], "embed_shadow": answers.get("embed_shadow") == expected["shadow"]},
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    for name in ("expected", "log", "answers"):
        ap.add_argument("--" + name, required=True)
    args = ap.parse_args()
    print(json.dumps(check(*(json.load(open(getattr(args, n))) for n in ("expected", "log", "answers"))), indent=1))
