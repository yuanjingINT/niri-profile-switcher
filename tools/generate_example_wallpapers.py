#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
# SPDX-FileCopyrightText: Niri Profile Switcher contributors
"""Generate both original sample wallpaper PNGs with Python's standard library."""
import argparse
from pathlib import Path
import struct
import zlib

PALETTES={"North":(21,37,57),"Signal":(48,21,33)}

def chunk(kind, payload):
    return struct.pack(">I",len(payload))+kind+payload+struct.pack(">I",zlib.crc32(kind+payload))

def image(rgb,w=640,h=360):
    image=[]
    for y in range(h):
        row=bytearray(b"\x00")
        for x in range(w):
            grain=((x*13+y*37)%97)/97
            wave=(36 if (x+2*y)//84%2==0 else 6)*y/h
            row.extend(min(int(v+wave+9*grain),255) for v in rgb)
        image.append(bytes(row))
    header=struct.pack(">IIBBBBB",w,h,8,2,0,0,0)
    return b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",header)+chunk(b"IDAT",zlib.compress(b"".join(image)))+chunk(b"IEND",b"")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check",action="store_true")
    a=parser.parse_args()
    root=Path(__file__).resolve().parent.parent/"examples"
    for name,rgb in PALETTES.items():
        path=root/name/"wallpapers"/"scene.png"
        data=image(rgb)
        if a.check:
            if path.read_bytes()!=data:
                raise SystemExit(f"Example artwork changed: {name}")
        else:
            path.write_bytes(data)

if __name__=="__main__":
    main()

