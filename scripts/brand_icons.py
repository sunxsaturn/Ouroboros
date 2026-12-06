#!/usr/bin/env python3
"""Original, deterministic Ouroboros Arcana glyph artwork for missing desktop icons.

All glyphs are native SVG.  The surrounding black escutcheon, crimson inlay,
and restrained silver detailing keep the complete icon family visually unified.
"""
from __future__ import annotations

import os
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

SVG_NAMESPACE = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG_NAMESPACE)


# Reusable, original vector symbols.  Each one is intentionally simple enough
# to remain legible at panel and file-list sizes, while the shared escutcheon
# supplies the illuminated-manuscript / heraldic identity.
SYMBOLS: dict[str, str] = {
    "reaper": """<path d="M48 137q26-62 52 0t52 0 52 0" fill="none" stroke="#b51e3a" stroke-width="13" stroke-linecap="round"/><path d="M54 165h148M75 191h106" stroke="#d9d5d7" stroke-width="7" stroke-linecap="round"/><path d="M128 72v40m-18-18 18-20 18 20" fill="none" stroke="#b51e3a" stroke-width="9" stroke-linecap="round" stroke-linejoin="round"/>""",
    "guitarix": """<rect x="58" y="73" width="140" height="116" rx="17" fill="#090b10" stroke="#b51e3a" stroke-width="9"/><path d="M75 98h106v20H75Z" fill="#70172a"/><circle cx="91" cy="150" r="20" fill="#0a0b0e" stroke="#d9d5d7" stroke-width="6"/><circle cx="153" cy="150" r="20" fill="#0a0b0e" stroke="#d9d5d7" stroke-width="6"/><circle cx="91" cy="150" r="5" fill="#b51e3a"/><circle cx="153" cy="150" r="5" fill="#b51e3a"/><path d="M107 84v12m18-12v12m18-12v12" stroke="#d9d5d7" stroke-width="5"/>""",
    "map": """<circle cx="128" cy="128" r="70" fill="#0a0b0e" stroke="#b51e3a" stroke-width="9"/><path d="M58 128h140M128 58q-38 70 0 140M128 58q38 70 0 140M72 91q56 30 112 0M72 165q56-30 112 0" fill="none" stroke="#d9d5d7" stroke-width="6"/><path d="m157 81 16 20-19 7-12-16Z" fill="#b51e3a"/>""",
    "calc": """<rect x="63" y="53" width="130" height="150" rx="12" fill="#0a0b0e" stroke="#b51e3a" stroke-width="9"/><path d="M79 73h98v32H79Z" fill="#70172a"/><path d="M79 118h98v69H79Z" fill="none" stroke="#d9d5d7" stroke-width="5"/><path d="M112 118v69m33-69v69M79 152h98" stroke="#b51e3a" stroke-width="5"/>""",
    "writer": """<path d="M72 52h92l28 29v124H72Z" fill="#0a0b0e" stroke="#b51e3a" stroke-width="9" stroke-linejoin="round"/><path d="M164 52v32h28" fill="none" stroke="#d9d5d7" stroke-width="7"/><path d="M93 110h74M93 133h74M93 156h55" stroke="#d9d5d7" stroke-width="7" stroke-linecap="round"/><path d="m139 190 51-51 13 13-51 51-18 5Z" fill="#b51e3a" stroke="#0a0b0e" stroke-width="5"/>""",
    "draw": """<path d="M128 51 205 128 128 205 51 128Z" fill="#0a0b0e" stroke="#b51e3a" stroke-width="9"/><circle cx="128" cy="128" r="43" fill="none" stroke="#d9d5d7" stroke-width="8"/><path d="m128 85 43 43-43 43-43-43Z" fill="none" stroke="#70172a" stroke-width="8"/><path d="m177 75 28-18 18 18-18 28Z" fill="#b51e3a" stroke="#0a0b0e" stroke-width="5"/>""",
    "impress": """<rect x="53" y="62" width="150" height="132" rx="12" fill="#0a0b0e" stroke="#b51e3a" stroke-width="9"/><path d="M72 82h112v91H72Z" fill="#70172a"/><path d="m91 147 25-37 20 24 17-18 22 31Z" fill="#0a0b0e" stroke="#d9d5d7" stroke-width="6" stroke-linejoin="round"/><circle cx="151" cy="104" r="9" fill="#d9d5d7"/>""",
    "database": """<ellipse cx="128" cy="79" rx="65" ry="25" fill="#70172a" stroke="#b51e3a" stroke-width="8"/><path d="M63 79v91c0 34 130 34 130 0V79" fill="#0a0b0e" stroke="#b51e3a" stroke-width="8"/><path d="M63 111c0 34 130 34 130 0M63 145c0 34 130 34 130 0" fill="none" stroke="#d9d5d7" stroke-width="6"/>""",
    "math": """<path d="M69 185 113 69l37 115 37-115" fill="none" stroke="#b51e3a" stroke-width="12" stroke-linecap="round" stroke-linejoin="round"/><path d="M53 199h150" stroke="#d9d5d7" stroke-width="7" stroke-linecap="round"/><path d="M87 52h82" stroke="#70172a" stroke-width="8" stroke-linecap="round"/>""",
    "startcenter": """<path d="m128 48 21 52 56 5-43 37 14 55-48-30-48 30 14-55-43-37 56-5Z" fill="#0a0b0e" stroke="#b51e3a" stroke-width="9" stroke-linejoin="round"/><circle cx="128" cy="128" r="22" fill="#70172a" stroke="#d9d5d7" stroke-width="6"/>""",
    "cpu": """<rect x="75" y="75" width="106" height="106" rx="12" fill="#0a0b0e" stroke="#b51e3a" stroke-width="9"/><rect x="101" y="101" width="54" height="54" rx="6" fill="#70172a" stroke="#d9d5d7" stroke-width="6"/><path d="M95 49v26m34-26v26m34-26v26M95 181v26m34-26v26m34-26v26M49 95h26m-26 34h26m-26 34h26m106-68h26m-26 34h26m-26 34h26" stroke="#d9d5d7" stroke-width="7" stroke-linecap="round"/>""",
    "lock": """<rect x="69" y="111" width="118" height="88" rx="13" fill="#0a0b0e" stroke="#b51e3a" stroke-width="9"/><path d="M91 111V91q0-39 37-39t37 39v20" fill="none" stroke="#d9d5d7" stroke-width="11"/><circle cx="128" cy="149" r="13" fill="#b51e3a"/><path d="M128 159v17" stroke="#b51e3a" stroke-width="9" stroke-linecap="round"/>""",
    "palette": """<path d="M128 53c-52 0-87 34-87 79 0 45 34 78 79 78h13c14 0 22-13 14-25-8-13-2-25 13-25h13c33 0 56-25 56-54 0-29-37-53-101-53Z" fill="#0a0b0e" stroke="#b51e3a" stroke-width="9"/><circle cx="86" cy="110" r="11" fill="#b51e3a"/><circle cx="120" cy="82" r="11" fill="#d9d5d7"/><circle cx="158" cy="87" r="11" fill="#70172a"/><circle cx="184" cy="119" r="11" fill="#d9d5d7"/>""",
    "camera": """<path d="M52 91h45l16-22h42l16 22h33v103H52Z" fill="#0a0b0e" stroke="#b51e3a" stroke-width="9" stroke-linejoin="round"/><circle cx="128" cy="143" r="39" fill="#0a0b0e" stroke="#d9d5d7" stroke-width="8"/><circle cx="128" cy="143" r="17" fill="#70172a" stroke="#b51e3a" stroke-width="6"/><circle cx="181" cy="109" r="7" fill="#b51e3a"/>""",
    "video": """<rect x="61" y="62" width="134" height="132" rx="10" fill="#0a0b0e" stroke="#b51e3a" stroke-width="9"/><path d="M91 62v132m74-132v132" stroke="#d9d5d7" stroke-width="7" stroke-dasharray="8 9"/><path d="m111 99 44 29-44 29Z" fill="#b51e3a" stroke="#d9d5d7" stroke-width="5" stroke-linejoin="round"/>""",
    "archive": """<path d="M57 80h142v40H57Z" fill="#70172a" stroke="#b51e3a" stroke-width="8"/><path d="M69 120h118v78H69Z" fill="#0a0b0e" stroke="#b51e3a" stroke-width="8"/><path d="M103 120v37h50v-37" fill="none" stroke="#d9d5d7" stroke-width="8"/><path d="M93 72h70" stroke="#d9d5d7" stroke-width="7" stroke-linecap="round"/>""",
    "system": """<circle cx="128" cy="128" r="53" fill="#0a0b0e" stroke="#b51e3a" stroke-width="11"/><circle cx="128" cy="128" r="19" fill="#70172a" stroke="#d9d5d7" stroke-width="7"/><path d="M128 51v24m0 106v24M51 128h24m106 0h24M73 73l17 17m76 76 17 17m0-110-17 17m-76 76-17 17" stroke="#b51e3a" stroke-width="15" stroke-linecap="round"/>""",
    "crest": """<path d="M128 48 190 68v65c0 42-26 68-62 86-36-18-62-44-62-86V68Z" fill="#0a0b0e" stroke="#b51e3a" stroke-width="9"/><path d="m128 79 9 35 35 9-35 9-9 35-9-35-35-9 35-9Z" fill="#70172a" stroke="#d9d5d7" stroke-width="5"/><path d="m94 63 34-18 34 18" fill="none" stroke="#b51e3a" stroke-width="7"/>""",
    "game": """<path d="M68 95q8-24 34-24h52q26 0 34 24l13 68q5 27-18 27-15 0-29-24h-52q-14 24-29 24-23 0-18-27Z" fill="#0a0b0e" stroke="#b51e3a" stroke-width="9"/><path d="M95 112v46m-23-23h46" stroke="#d9d5d7" stroke-width="10" stroke-linecap="round"/><circle cx="165" cy="119" r="8" fill="#b51e3a"/><circle cx="178" cy="146" r="8" fill="#d9d5d7"/>""",
    "sword": """<path d="M128 28 148 123 128 151 108 123Z" fill="#d9d5d7" stroke="#70172a" stroke-width="7" stroke-linejoin="round"/><path d="M128 42v91" stroke="#b51e3a" stroke-width="5" stroke-linecap="round"/><path d="M84 128q44-17 88 0l-12 18q-32-11-64 0Z" fill="#b51e3a" stroke="#0a0b0e" stroke-width="6" stroke-linejoin="round"/><path d="M113 143h30l10 43-25 22-25-22Z" fill="#0a0b0e" stroke="#b51e3a" stroke-width="7" stroke-linejoin="round"/><path d="M128 151v47m-9-26h18" stroke="#d9d5d7" stroke-width="4" stroke-linecap="round"/><circle cx="128" cy="211" r="11" fill="#b51e3a" stroke="#d9d5d7" stroke-width="4"/>""",
    "folder": """<path d="M49 88h65l18 18h85v99H49Z" fill="#0a0b0e" stroke="#b51e3a" stroke-width="9" stroke-linejoin="round"/><path d="M54 119h166l-18 86H49Z" fill="#70172a" stroke="#d9d5d7" stroke-width="6" stroke-linejoin="round"/>""",
    "document": """<path d="M71 50h86l31 31v137H71Z" fill="#0a0b0e" stroke="#b51e3a" stroke-width="9" stroke-linejoin="round"/><path d="M157 50v34h31" fill="none" stroke="#d9d5d7" stroke-width="7"/><path d="M91 111h75m-75 25h75m-75 25h58" stroke="#b51e3a" stroke-width="7" stroke-linecap="round"/>""",
    "pdf": """<path d="M71 50h86l31 31v137H71Z" fill="#0a0b0e" stroke="#b51e3a" stroke-width="9" stroke-linejoin="round"/><path d="M157 50v34h31" fill="none" stroke="#d9d5d7" stroke-width="7"/><path d="M91 137h80M107 119l-16 18 16 18m48-36 16 18-16 18" fill="none" stroke="#b51e3a" stroke-width="8" stroke-linecap="round" stroke-linejoin="round"/>""",
    "image": """<rect x="50" y="67" width="156" height="126" rx="10" fill="#0a0b0e" stroke="#b51e3a" stroke-width="9"/><circle cx="164" cy="103" r="13" fill="#d9d5d7"/><path d="m63 173 43-48 27 27 25-30 36 51Z" fill="#70172a" stroke="#d9d5d7" stroke-width="6" stroke-linejoin="round"/>""",
    "audio": """<path d="M81 143V93l105-23v124" fill="none" stroke="#b51e3a" stroke-width="11" stroke-linejoin="round"/><ellipse cx="66" cy="164" rx="24" ry="17" fill="#0a0b0e" stroke="#d9d5d7" stroke-width="8"/><ellipse cx="171" cy="195" rx="24" ry="17" fill="#0a0b0e" stroke="#d9d5d7" stroke-width="8"/>""",
    "font": """<path d="m57 190 53-132h24l64 132h-28l-14-35H96l-13 35Z" fill="#0a0b0e" stroke="#b51e3a" stroke-width="8" stroke-linejoin="round"/><path d="M104 132h42l-22-51Z" fill="#70172a" stroke="#d9d5d7" stroke-width="5"/>""",
    "network": """<circle cx="128" cy="69" r="22" fill="#0a0b0e" stroke="#b51e3a" stroke-width="8"/><circle cx="68" cy="177" r="22" fill="#0a0b0e" stroke="#d9d5d7" stroke-width="8"/><circle cx="188" cy="177" r="22" fill="#0a0b0e" stroke="#d9d5d7" stroke-width="8"/><path d="m117 88-38 67m62-67 38 67M90 177h76" fill="none" stroke="#b51e3a" stroke-width="9"/>""",
    "drive": """<rect x="51" y="86" width="154" height="107" rx="12" fill="#0a0b0e" stroke="#b51e3a" stroke-width="9"/><path d="M69 146h118" stroke="#d9d5d7" stroke-width="6"/><circle cx="169" cy="169" r="7" fill="#b51e3a"/><path d="M83 112h64" stroke="#70172a" stroke-width="8" stroke-linecap="round"/>""",
    "keyboard": """<rect x="45" y="85" width="166" height="103" rx="12" fill="#0a0b0e" stroke="#b51e3a" stroke-width="9"/><path d="M67 111h12m15 0h12m15 0h12m15 0h12m15 0h12M67 137h12m15 0h12m15 0h12m15 0h12m15 0h12M83 163h100" stroke="#d9d5d7" stroke-width="8" stroke-linecap="round"/>""",
    "headphones": """<path d="M62 138v-15q0-67 66-67t66 67v15" fill="none" stroke="#b51e3a" stroke-width="15" stroke-linecap="round"/><rect x="51" y="126" width="34" height="64" rx="12" fill="#0a0b0e" stroke="#d9d5d7" stroke-width="8"/><rect x="171" y="126" width="34" height="64" rx="12" fill="#0a0b0e" stroke="#d9d5d7" stroke-width="8"/>""",
    "battery": """<rect x="54" y="83" width="148" height="95" rx="12" fill="#0a0b0e" stroke="#b51e3a" stroke-width="9"/><path d="M202 112h13v37h-13Z" fill="#b51e3a"/><path d="m119 97-22 39h25l-9 29 36-47h-26l10-21Z" fill="#d9d5d7"/>""",
    "warning": """<path d="m128 47 88 155H40Z" fill="#0a0b0e" stroke="#b51e3a" stroke-width="10" stroke-linejoin="round"/><path d="M128 99v48" stroke="#d9d5d7" stroke-width="13" stroke-linecap="round"/><circle cx="128" cy="171" r="8" fill="#b51e3a"/>""",
    "info": """<circle cx="128" cy="128" r="77" fill="#0a0b0e" stroke="#b51e3a" stroke-width="10"/><circle cx="128" cy="83" r="9" fill="#d9d5d7"/><path d="M128 117v57" stroke="#d9d5d7" stroke-width="14" stroke-linecap="round"/>""",
    "error": """<circle cx="128" cy="128" r="77" fill="#0a0b0e" stroke="#b51e3a" stroke-width="10"/><path d="m95 95 66 66m0-66-66 66" stroke="#d9d5d7" stroke-width="14" stroke-linecap="round"/>""",
    "check": """<circle cx="128" cy="128" r="77" fill="#0a0b0e" stroke="#b51e3a" stroke-width="10"/><path d="m83 130 30 31 63-69" fill="none" stroke="#d9d5d7" stroke-width="15" stroke-linecap="round" stroke-linejoin="round"/>""",
    "search": """<circle cx="110" cy="108" r="49" fill="#0a0b0e" stroke="#b51e3a" stroke-width="10"/><path d="m148 145 52 52" stroke="#d9d5d7" stroke-width="16" stroke-linecap="round"/>""",
    "refresh": """<path d="M184 102a61 61 0 0 0-102-17L65 105m0-37v37h37M72 155a61 61 0 0 0 102 17l17-20m0 37v-37h-37" fill="none" stroke="#b51e3a" stroke-width="11" stroke-linecap="round" stroke-linejoin="round"/>""",
    "copy": """<rect x="91" y="62" width="101" height="126" rx="9" fill="#0a0b0e" stroke="#b51e3a" stroke-width="8"/><rect x="63" y="88" width="101" height="126" rx="9" fill="#0a0b0e" stroke="#d9d5d7" stroke-width="8"/><path d="M84 124h58m-58 23h58" stroke="#b51e3a" stroke-width="7" stroke-linecap="round"/>""",
    "cut": """<circle cx="75" cy="85" r="19" fill="#0a0b0e" stroke="#b51e3a" stroke-width="8"/><circle cx="75" cy="174" r="19" fill="#0a0b0e" stroke="#b51e3a" stroke-width="8"/><path d="m91 98 109 86m-109-10 109-86" stroke="#d9d5d7" stroke-width="10" stroke-linecap="round"/>""",
    "paste": """<path d="M87 69h82v26h26v115H61V95h26Z" fill="#0a0b0e" stroke="#b51e3a" stroke-width="9"/><path d="M104 69q0-19 24-19t24 19v26h-48Z" fill="#70172a" stroke="#d9d5d7" stroke-width="7"/><path d="M89 130h77m-77 25h77" stroke="#d9d5d7" stroke-width="7" stroke-linecap="round"/>""",
    "plus": """<path d="M110 54h36v56h56v36h-56v56h-36v-56H54v-36h56Z" fill="#0a0b0e" stroke="#b51e3a" stroke-width="8" stroke-linejoin="round"/>""",
    "minus": """<path d="M54 110h148v36H54Z" fill="#0a0b0e" stroke="#b51e3a" stroke-width="8"/>""",
    "trash": """<path d="M74 81h108l-8 121H82Z" fill="#0a0b0e" stroke="#b51e3a" stroke-width="9"/><path d="M63 69h130m-83-16h36" stroke="#d9d5d7" stroke-width="9" stroke-linecap="round"/><path d="M108 105v75m40-75v75" stroke="#70172a" stroke-width="8"/>""",
    "home": """<path d="m42 119 86-70 86 70v90h-62v-59h-48v59H42Z" fill="#0a0b0e" stroke="#b51e3a" stroke-width="9" stroke-linejoin="round"/><path d="M111 209v-56h34v56" fill="none" stroke="#d9d5d7" stroke-width="7"/>""",
    "arrowup": """<path d="m128 52 76 85h-48v75h-56v-75H52Z" fill="#0a0b0e" stroke="#b51e3a" stroke-width="9" stroke-linejoin="round"/>""",
    "arrowdown": """<path d="m52 123h48V48h56v75h48l-76 85Z" fill="#0a0b0e" stroke="#b51e3a" stroke-width="9" stroke-linejoin="round"/>""",
    "close": """<path d="m67 67 122 122m0-122L67 189" stroke="#b51e3a" stroke-width="22" stroke-linecap="round"/><path d="m77 67 112 112m0-112L77 179" stroke="#d9d5d7" stroke-width="5" stroke-linecap="round"/>""",
    "minimize": """<path d="M56 143h144v24H56Z" fill="#b51e3a" stroke="#0a0b0e" stroke-width="5"/>""",
    "maximize": """<rect x="58" y="58" width="140" height="140" rx="8" fill="none" stroke="#b51e3a" stroke-width="12"/><path d="M58 91h140" stroke="#d9d5d7" stroke-width="8"/>""",
    "logout": """<path d="M60 54h75v28H88v92h47v28H60Z" fill="#0a0b0e" stroke="#b51e3a" stroke-width="8"/><path d="M117 128h84m-30-30 30 30-30 30" fill="none" stroke="#d9d5d7" stroke-width="11" stroke-linecap="round" stroke-linejoin="round"/>""",
    "shutdown": """<path d="M128 52v80" stroke="#d9d5d7" stroke-width="13" stroke-linecap="round"/><path d="M89 82a68 68 0 1 0 78 0" fill="none" stroke="#b51e3a" stroke-width="13" stroke-linecap="round"/>""",
    "category": """<path d="M56 57h56v56H56Zm88 0h56v56h-56ZM56 145h56v56H56Zm88 0h56v56h-56Z" fill="#0a0b0e" stroke="#b51e3a" stroke-width="8"/><circle cx="84" cy="85" r="8" fill="#d9d5d7"/><path d="M161 84h27m-27 87h27" stroke="#d9d5d7" stroke-width="6"/>""",
    "emblem": """<path d="M128 48 193 73v66q0 44-65 77-65-33-65-77V73Z" fill="#0a0b0e" stroke="#b51e3a" stroke-width="9"/><path d="m128 88 10 29 30 10-30 10-10 29-10-29-30-10 30-10Z" fill="#70172a" stroke="#d9d5d7" stroke-width="5"/>""",
    "terminal": """<rect x="47" y="62" width="162" height="132" rx="12" fill="#0a0b0e" stroke="#b51e3a" stroke-width="9"/><path d="m76 99 30 28-30 28m47 0h46" fill="none" stroke="#d9d5d7" stroke-width="9" stroke-linecap="round" stroke-linejoin="round"/>""",
    "preferences": """<circle cx="128" cy="128" r="59" fill="none" stroke="#b51e3a" stroke-width="17"/><circle cx="128" cy="128" r="21" fill="#0a0b0e" stroke="#d9d5d7" stroke-width="8"/><path d="M128 47v22m0 118v22M47 128h22m118 0h22" stroke="#b51e3a" stroke-width="12" stroke-linecap="round"/>""",
    "music": """<path d="M105 70v92m0-92 65-16v90" fill="none" stroke="#b51e3a" stroke-width="11" stroke-linecap="round"/><ellipse cx="81" cy="174" rx="25" ry="17" fill="#0a0b0e" stroke="#d9d5d7" stroke-width="8"/><ellipse cx="146" cy="158" rx="25" ry="17" fill="#0a0b0e" stroke="#d9d5d7" stroke-width="8"/>""",
    "film": """<rect x="51" y="68" width="154" height="120" rx="10" fill="#0a0b0e" stroke="#b51e3a" stroke-width="9"/><path d="M80 68v120m96-120v120" stroke="#d9d5d7" stroke-width="8" stroke-dasharray="9 9"/><path d="m105 101 48 27-48 27Z" fill="#b51e3a"/>""",
    "disk": """<circle cx="128" cy="128" r="75" fill="#0a0b0e" stroke="#b51e3a" stroke-width="9"/><circle cx="128" cy="128" r="31" fill="none" stroke="#d9d5d7" stroke-width="7"/><circle cx="128" cy="128" r="8" fill="#b51e3a"/>""",
    "web": """<circle cx="128" cy="128" r="74" fill="#0a0b0e" stroke="#b51e3a" stroke-width="9"/><path d="M54 128h148M128 54q-39 74 0 148m0-148q39 74 0 148M69 91h118M69 165h118" fill="none" stroke="#d9d5d7" stroke-width="6"/>""",
}


# Per-icon assignments: directory context -> basename -> (accessible title, symbol).
# These aliases fill application-ID gaps found during the desktop inventory; the
# remaining groups supply a complete, coherent starter vocabulary for file and
# device surfaces. Unknown names still safely fall back through hicolor.
ICON_ARTWORK: dict[str, dict[str, tuple[str, str]]] = {
    "apps": {
        "cockos-reaper.svg": ("REAPER Digital Audio Workstation", "reaper"),
        "gx_head.svg": ("Guitarix Amplifier", "guitarix"),
        "map-globe.svg": ("Arcane Cartography Globe", "map"),
        "libreoffice-calc.svg": ("LibreOffice Calc", "calc"),
        "libreoffice-writer.svg": ("LibreOffice Writer", "writer"),
        "libreoffice-draw.svg": ("LibreOffice Draw", "draw"),
        "libreoffice-impress.svg": ("LibreOffice Impress", "impress"),
        "libreoffice-base.svg": ("LibreOffice Base", "database"),
        "libreoffice-math.svg": ("LibreOffice Math", "math"),
        "libreoffice-startcenter.svg": ("LibreOffice Start Center", "startcenter"),
        "hwloc.svg": ("Hardware Locality", "cpu"),
        "pinentry.svg": ("Pinentry Credential Prompt", "lock"),
        "preferences-desktop-theme.svg": ("Desktop Theme Preferences", "palette"),
        "qv4l2.svg": ("Video4Linux Camera Controls", "camera"),
        "qvidcap.svg": ("Video Capture Utility", "video"),
        "xarchiver.svg": ("Xarchiver", "archive"),
        "applications-system-symbolic.svg": ("System Applications", "system"),
        "org.xfce.about.svg": ("About XFCE", "crest"),
        "steam_icon_601150.svg": ("Steam Game", "game"),
        "steam_icon_220440.svg": ("Steam Game", "sword"),
    },
    "mimetypes": {
        "text-x-generic.svg": ("Text Document", "document"),
        "text-markdown.svg": ("Markdown Document", "document"),
        "application-pdf.svg": ("PDF Document", "pdf"),
        "application-zip.svg": ("ZIP Archive", "archive"),
        "application-x-archive.svg": ("Archive File", "archive"),
        "application-x-compressed-tar.svg": ("Compressed TAR Archive", "archive"),
        "application-x-executable.svg": ("Executable Program", "system"),
        "application-x-shellscript.svg": ("Shell Script", "terminal"),
        "application-octet-stream.svg": ("Binary File", "disk"),
        "application-vnd.oasis.opendocument.text.svg": ("OpenDocument Text", "writer"),
        "application-vnd.oasis.opendocument.spreadsheet.svg": ("OpenDocument Spreadsheet", "calc"),
        "application-vnd.oasis.opendocument.presentation.svg": ("OpenDocument Presentation", "impress"),
        "application-msword.svg": ("Word Document", "writer"),
        "audio-x-generic.svg": ("Audio File", "audio"),
        "audio-mpeg.svg": ("MPEG Audio", "music"),
        "audio-flac.svg": ("FLAC Audio", "audio"),
        "audio-ogg.svg": ("Ogg Audio", "music"),
        "video-x-generic.svg": ("Video File", "video"),
        "video-mp4.svg": ("MP4 Video", "film"),
        "video-x-matroska.svg": ("Matroska Video", "film"),
        "image-jpeg.svg": ("JPEG Image", "image"),
        "image-png.svg": ("PNG Image", "image"),
        "image-svg+xml.svg": ("SVG Vector Image", "draw"),
        "image-webp.svg": ("WebP Image", "image"),
        "font-x-generic.svg": ("Font File", "font"),
    },
    "places": {
        "folder.svg": ("Folder", "folder"),
        "folder-open.svg": ("Open Folder", "folder"),
        "folder-home.svg": ("Home Folder", "home"),
        "folder-documents.svg": ("Documents Folder", "folder"),
        "folder-download.svg": ("Downloads Folder", "folder"),
        "folder-music.svg": ("Music Folder", "folder"),
        "folder-pictures.svg": ("Pictures Folder", "folder"),
        "folder-videos.svg": ("Videos Folder", "folder"),
        "folder-desktop.svg": ("Desktop Folder", "folder"),
        "folder-publicshare.svg": ("Public Share Folder", "folder"),
        "folder-templates.svg": ("Templates Folder", "folder"),
        "folder-recent.svg": ("Recent Files Folder", "folder"),
        "user-home.svg": ("Home Directory", "home"),
        "network-server.svg": ("Network Server", "network"),
        "network-workgroup.svg": ("Network Workgroup", "network"),
    },
    "devices": {
        "computer.svg": ("Computer", "cpu"),
        "drive-harddisk.svg": ("Hard Disk Drive", "drive"),
        "drive-harddisk-usb.svg": ("USB Hard Disk", "drive"),
        "drive-removable-media.svg": ("Removable Drive", "drive"),
        "drive-optical.svg": ("Optical Drive", "disk"),
        "media-optical.svg": ("Optical Disc", "disk"),
        "media-flash.svg": ("Flash Storage", "disk"),
        "camera-photo.svg": ("Photo Camera", "camera"),
        "camera-video.svg": ("Video Camera", "video"),
        "input-keyboard.svg": ("Keyboard", "keyboard"),
        "input-mouse.svg": ("Mouse", "keyboard"),
        "audio-card.svg": ("Audio Device", "audio"),
        "audio-headphones.svg": ("Headphones", "headphones"),
        "audio-speakers.svg": ("Speakers", "audio"),
        "video-display.svg": ("Display", "preferences"),
        "printer.svg": ("Printer", "document"),
    },
    "status": {
        "dialog-error.svg": ("Error", "error"),
        "dialog-information.svg": ("Information", "info"),
        "dialog-warning.svg": ("Warning", "warning"),
        "dialog-password.svg": ("Password Required", "lock"),
        "network-idle.svg": ("Network Idle", "network"),
        "network-offline.svg": ("Network Offline", "network"),
        "network-transmit-receive.svg": ("Network Activity", "network"),
        "network-wireless.svg": ("Wireless Network", "network"),
        "network-wired.svg": ("Wired Network", "network"),
        "network-vpn.svg": ("VPN Connection", "lock"),
        "audio-volume-high.svg": ("High Volume", "audio"),
        "audio-volume-low.svg": ("Low Volume", "audio"),
        "audio-volume-muted.svg": ("Muted Audio", "audio"),
        "microphone-sensitivity-high.svg": ("Microphone Active", "audio"),
        "microphone-sensitivity-muted.svg": ("Microphone Muted", "audio"),
        "battery.svg": ("Battery", "battery"),
        "battery-full.svg": ("Battery Full", "battery"),
        "battery-low.svg": ("Battery Low", "battery"),
        "user-available.svg": ("User Available", "check"),
        "user-busy.svg": ("User Busy", "warning"),
        "user-away.svg": ("User Away", "info"),
        "emblem-important.svg": ("Important", "emblem"),
        "emblem-symbolic-link.svg": ("Symbolic Link", "emblem"),
        "emblem-readonly.svg": ("Read Only", "lock"),
        "emblem-shared.svg": ("Shared", "network"),
        "emblem-favorite.svg": ("Favorite", "startcenter"),
        "ouroboros-waybar-launcher.svg": ("Waybar Application Launcher", "category"),
        "ouroboros-waybar-power.svg": ("Waybar Power Menu", "shutdown"),
        "ouroboros-waybar-workspace-active.svg": ("Active Workspace", "check"),
        "ouroboros-waybar-workspace-idle.svg": ("Inactive Workspace", "emblem"),
        "ouroboros-waybar-window.svg": ("Active Window", "maximize"),
        "ouroboros-waybar-media.svg": ("Media Player", "music"),
        "ouroboros-waybar-cpu.svg": ("Processor Load", "cpu"),
        "ouroboros-waybar-memory.svg": ("Memory Usage", "database"),
        "ouroboros-waybar-temperature.svg": ("System Temperature", "warning"),
        "ouroboros-waybar-disk.svg": ("Disk Storage", "drive"),
        "ouroboros-waybar-network.svg": ("Network Connection", "network"),
        "ouroboros-waybar-bluetooth.svg": ("Bluetooth", "system"),
        "ouroboros-waybar-audio.svg": ("Audio Volume", "audio"),
        "ouroboros-waybar-notifications.svg": ("Notifications", "info"),
        "ouroboros-waybar-language.svg": ("Keyboard Layout", "keyboard"),
        "ouroboros-waybar-idle.svg": ("Idle Inhibitor", "lock"),
        "ouroboros-waybar-updates.svg": ("System Updates", "refresh"),
    },
    "actions": {
        "document-open.svg": ("Open Document", "document"),
        "document-save.svg": ("Save Document", "document"),
        "edit-copy.svg": ("Copy", "copy"),
        "edit-cut.svg": ("Cut", "cut"),
        "edit-paste.svg": ("Paste", "paste"),
        "edit-undo.svg": ("Undo", "arrowup"),
        "edit-redo.svg": ("Redo", "arrowdown"),
        "edit-delete.svg": ("Delete", "trash"),
        "edit-find.svg": ("Find", "search"),
        "system-search.svg": ("Search", "search"),
        "view-refresh.svg": ("Refresh", "refresh"),
        "go-home.svg": ("Go Home", "home"),
        "go-up.svg": ("Go Up", "arrowup"),
        "go-down.svg": ("Go Down", "arrowdown"),
        "list-add.svg": ("Add", "plus"),
        "list-remove.svg": ("Remove", "minus"),
        "window-close.svg": ("Close Window", "close"),
        "window-minimize.svg": ("Minimize Window", "minimize"),
        "window-maximize.svg": ("Maximize Window", "maximize"),
        "application-exit.svg": ("Exit Application", "logout"),
        "system-log-out.svg": ("Log Out", "logout"),
        "system-reboot.svg": ("Reboot", "refresh"),
        "system-shutdown.svg": ("Shut Down", "shutdown"),
        "preferences-system.svg": ("System Preferences", "preferences"),
    },
    "categories": {
        "applications-system.svg": ("System Applications", "system"),
        "applications-utilities.svg": ("Utilities", "category"),
        "applications-multimedia.svg": ("Multimedia Applications", "audio"),
        "applications-internet.svg": ("Internet Applications", "network"),
        "applications-games.svg": ("Games", "game"),
        "applications-graphics.svg": ("Graphics Applications", "image"),
        "applications-office.svg": ("Office Applications", "document"),
        "preferences-desktop.svg": ("Desktop Preferences", "preferences"),
        "preferences-system.svg": ("System Preferences", "preferences"),
    },
    "emblems": {
        "emblem-default.svg": ("Default Emblem", "emblem"),
        "emblem-important.svg": ("Important Emblem", "emblem"),
        "emblem-favorite.svg": ("Favorite Emblem", "startcenter"),
        "emblem-shared.svg": ("Shared Emblem", "network"),
        "emblem-symbolic-link.svg": ("Link Emblem", "emblem"),
    },
}


def _render_heraldic_svg(title: str, glyph_markup: str) -> bytes:
    """Render a medieval Arcana sigil around a trusted, validated centre glyph."""
    if not title or not glyph_markup:
        raise ValueError("Unknown Arcana icon title or glyph.")
    safe_title = escape(title)
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256" viewBox="0 0 256 256" data-theme="medieval-heraldic" data-primary-motif="crossed-swords">
<title>{safe_title}</title>
<desc>Obsidian heater shield with engraved silver edging, crossed crimson-and-steel broadswords, and a distinct heraldic centre glyph.</desc>
<defs>
  <radialGradient id="obsidian"><stop stop-color="#241018"/><stop offset=".72" stop-color="#10090d"/><stop offset="1" stop-color="#080b10"/></radialGradient>
  <linearGradient id="crimson" x2="0" y2="1"><stop stop-color="#d13b56"/><stop offset=".5" stop-color="#b51e3a"/><stop offset="1" stop-color="#70172a"/></linearGradient>
  <linearGradient id="silver" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#f0edf1"/><stop offset=".48" stop-color="#aeb4c0"/><stop offset="1" stop-color="#d9d5d7"/></linearGradient>
  <linearGradient id="blade" x1="0" y1="0" x2="1" y2="0"><stop stop-color="#8e96a5"/><stop offset=".46" stop-color="#f0edf1"/><stop offset="1" stop-color="#aeb4c0"/></linearGradient>
</defs>
<!-- Medieval heater shield: the silhouette replaces the old radial star medallion. -->
<path d="M128 9 216 37v75c0 64-35 105-88 135-53-30-88-71-88-135V37Z" fill="url(#obsidian)" stroke="url(#crimson)" stroke-width="7" stroke-linejoin="round"/>
<path d="M128 20 204 44v68c0 56-29 93-76 121-47-28-76-65-76-121V44Z" fill="none" stroke="url(#silver)" stroke-width="2.5" opacity=".82"/>
<path d="M128 29 194 50v61c0 49-25 82-66 108-41-26-66-59-66-108V50Z" fill="none" stroke="#70172a" stroke-width="2" stroke-dasharray="2 7"/>
<!-- Small crown, rivets and engraved side flourishes. -->
<path d="m103 37 8-13 17 10 17-10 8 13v10h-50Z" fill="url(#crimson)" stroke="url(#silver)" stroke-width="2" stroke-linejoin="round"/>
<path d="M111 39v-5m17 1v-7m17 12v-6" stroke="#d9d5d7" stroke-width="2" stroke-linecap="round"/>
<g fill="#b51e3a" stroke="#d9d5d7" stroke-width="1.5">
  <circle cx="61" cy="57" r="3.5"/><circle cx="195" cy="57" r="3.5"/>
  <circle cx="52" cy="112" r="3.5"/><circle cx="204" cy="112" r="3.5"/>
  <circle cx="128" cy="226" r="3.5"/>
</g>
<g fill="none" stroke="#b51e3a" stroke-width="2.5" stroke-linecap="round" opacity=".9">
  <path d="M52 76q12-9 20 2-9 2-10 12m132-14q-12-9-20 2 9 2 10 12"/>
  <path d="M57 143q13 4 10 18m132-18q-13 4-10 18"/>
</g>
<!-- Crossed broadswords are the family motif; each blade is separately tagged for tests. -->
<g id="heraldic-crossed-broadswords" opacity=".88">
  <g data-weapon="sword" transform="rotate(-45 128 128)" stroke-linejoin="round">
    <path d="M128 17 143 100 128 119 113 100Z" fill="url(#blade)" stroke="#70172a" stroke-width="4"/>
    <path d="M128 28v78" stroke="#b51e3a" stroke-width="2.5" stroke-linecap="round"/>
    <path d="M91 101q37-14 74 0l-9 15q-28-9-56 0Z" fill="url(#crimson)" stroke="#0a0b0e" stroke-width="4"/>
    <path d="M118 112h20l9 39-19 17-19-17Z" fill="#10090d" stroke="#b51e3a" stroke-width="4"/>
    <path d="M128 119v38m-6-20h12" stroke="#d9d5d7" stroke-width="2.5" stroke-linecap="round"/>
    <circle cx="128" cy="169" r="8" fill="url(#crimson)" stroke="url(#silver)" stroke-width="3"/>
  </g>
  <g data-weapon="sword" transform="rotate(45 128 128)" stroke-linejoin="round">
    <path d="M128 17 143 100 128 119 113 100Z" fill="url(#blade)" stroke="#70172a" stroke-width="4"/>
    <path d="M128 28v78" stroke="#b51e3a" stroke-width="2.5" stroke-linecap="round"/>
    <path d="M91 101q37-14 74 0l-9 15q-28-9-56 0Z" fill="url(#crimson)" stroke="#0a0b0e" stroke-width="4"/>
    <path d="M118 112h20l9 39-19 17-19-17Z" fill="#10090d" stroke="#b51e3a" stroke-width="4"/>
    <path d="M128 119v38m-6-20h12" stroke="#d9d5d7" stroke-width="2.5" stroke-linecap="round"/>
    <circle cx="128" cy="169" r="8" fill="url(#crimson)" stroke="url(#silver)" stroke-width="3"/>
  </g>
</g>
<!-- Distinct application/file/device glyphs remain legible above the swords. -->
<g data-role="semantic-glyph" transform="translate(128 128) scale(.68) translate(-128 -128)">
{glyph_markup}
</g>
<path d="m113 232 15-9 15 9" fill="none" stroke="#b51e3a" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>
</svg>
"""
    return svg.encode("utf-8")


def render_svg(title: str, symbol: str) -> bytes:
    """Render a generated semantic glyph in the medieval crossed-sword frame."""
    if symbol not in SYMBOLS:
        raise ValueError("Unknown Arcana icon title or symbol.")
    glyph = (
        '<g data-role="semantic-glyph" '
        'transform="translate(128 128) scale(.68) translate(-128 -128)">'
        f'{SYMBOLS[symbol]}</g>'
    )
    return _render_heraldic_svg(title, glyph)


def decorate_existing_svg(title: str, source: bytes) -> bytes:
    """Retain a curated app's original central glyph inside the medieval sword shield.

    The old shared starburst/ring background is removed, but app-specific paths,
    shapes and gradients remain. Only a small, explicit SVG vocabulary is accepted.
    """
    if not title or not source or len(source) > 2 * 1024 * 1024:
        raise ValueError("The curated application icon is empty or oversized.")
    try:
        root = ET.fromstring(source)
    except (UnicodeError, ET.ParseError) as exc:
        raise ValueError("The curated application icon is not valid SVG XML.") from exc
    if root.tag != f"{{{SVG_NAMESPACE}}}svg":
        raise ValueError("The curated application icon does not have an SVG root.")
    view_box = root.get("viewBox", "")
    parts = [part for part in re.split(r"[ ,]+", view_box.strip()) if part]
    try:
        values = [float(part) for part in parts]
    except ValueError as exc:
        raise ValueError("The curated application icon has an invalid viewBox.") from exc
    if len(values) != 4 or values[2] <= 0 or values[3] <= 0:
        raise ValueError("The curated application icon has an invalid viewBox.")

    allowed = {
        "defs", "linearGradient", "radialGradient", "stop", "path", "circle",
        "ellipse", "rect", "g", "polygon", "polyline", "line", "clipPath",
    }
    for node in root.iter():
        local = node.tag.rsplit("}", 1)[-1]
        if local not in allowed and node is not root:
            raise ValueError(f"Unsupported element in curated application SVG: {local}")
        for key, value in node.attrib.items():
            if key.casefold().startswith("on"):
                raise ValueError("Event handlers are not accepted in curated application SVGs.")
            if key.rsplit("}", 1)[-1] == "href" and not value.startswith("#"):
                raise ValueError("External SVG references are not accepted.")

    def shared_background(node: ET.Element) -> bool:
        local = node.tag.rsplit("}", 1)[-1]
        if local == "path":
            return (
                node.get("fill") == "url(#f)"
                and node.get("stroke") == "url(#s)"
            ) or node.get("d", "").startswith("M180 14 215 30")
        if local == "circle":
            return (
                node.get("cx") == "180"
                and node.get("cy") == "180"
                and float(node.get("r", "0")) >= 100
            )
        if local == "g":
            return any(
                child.tag.rsplit("}", 1)[-1] == "path"
                and child.get("d", "").startswith("m180 45")
                for child in node
            )
        return False

    retained = [
        ET.tostring(child, encoding="unicode")
        for child in root
        if not shared_background(child)
    ]
    if not any("<path" in item or "<circle" in item or "<rect" in item for item in retained):
        raise ValueError("The curated application icon contains no retained central glyph.")

    # The known Arcana app assets share a 360-unit viewBox. The cropped nested
    # viewport removes residual empty margins while preserving each brand mark.
    nested = (
        '<svg x="32" y="34" width="192" height="188" '
        'viewBox="40 30 280 300" preserveAspectRatio="xMidYMid meet">'
        + "".join(retained)
        + "</svg>"
    )
    glyph = (
        '<g data-role="semantic-glyph" '
        'transform="translate(128 128) scale(.68) translate(-128 -128)">'
        + nested
        + "</g>"
    )
    return _render_heraldic_svg(title, glyph)


def iter_assets():
    """Yield (context, filename, title, symbol) in stable order."""
    for context in sorted(ICON_ARTWORK):
        for filename, (title, symbol) in sorted(ICON_ARTWORK[context].items()):
            yield context, filename, title, symbol


def _application_icon_roots() -> tuple[Path, ...]:
    """Return standard XDG and Flatpak application-entry directories."""
    home = Path.home()
    configured_data_home = os.environ.get("XDG_DATA_HOME")
    data_home = Path(configured_data_home) if configured_data_home else home / ".local/share"
    if not data_home.is_absolute():
        data_home = home / ".local/share"
    return tuple(dict.fromkeys((
        Path("/usr/share/applications"),
        Path("/usr/local/share/applications"),
        Path("/var/lib/flatpak/exports/share/applications"),
        home / ".local/share/applications",
        data_home / "applications",
        data_home / "flatpak/exports/share/applications",
    )))


def iter_installed_application_icons(roots: tuple[Path, ...] | None = None):
    """Yield every safe, named Icon= value declared by installed desktop files.

    Existing hand-authored glyphs take precedence; unknown installed apps receive
    deterministic Arcana fallback sigils so they never show an unrelated default
    icon. Absolute-path icons are intentionally not copied or rewritten.
    """
    import re

    safe = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.+@-]{0,180}$")
    known = {Path(name).stem for name in (
        "firefox.svg", "easyeffects.svg", "qpwgraph.svg", "guitarix.svg", "calf.svg",
        "steam.svg", "prismlauncher.svg", "org.prismlauncher.PrismLauncher.svg",
        "heroic.svg", "com.heroicgameslauncher.hgl.svg", "discord.svg",
        "com.discordapp.Discord.svg", "spotify.svg", "spotify-launcher.svg",
        "com.spotify.Client.svg", "whatsie.svg", "com.ktechpit.whatsie.svg",
        "reaper.svg", "hyprshot.svg", "thunar.svg", "org.xfce.thunar.svg",
        "utilities-terminal.svg", "fuzzel.svg", "ouroboros-settings.svg",
        "org.archhyprland.Settings.svg", "ouroboros-power.svg",
        "org.archhyprland.PowerMenu.svg", "ouroboros-wallpaper.svg",
        "org.archhyprland.Wallpaper.svg", "ouroboros-image-viewer.svg",
        "org.ouroboros.ImageViewer.svg", "ouroboros-control-center.svg",
        "org.archhyprland.ControlCenter.svg", "ouroboros-crest.svg",
        "preferences-system.svg", "system-shutdown.svg",
        "preferences-desktop-wallpaper.svg", "image-x-generic.svg", "kitty.svg",
        "calf-plugins.svg", "com.github.wwmm.easyeffects.svg",
        "org.rncbc.qpwgraph.svg", "spotify-client.svg",
    )} | {Path(name).stem for name in ICON_ARTWORK["apps"]}
    discovered: set[str] = set()
    search_roots = roots if roots is not None else _application_icon_roots()
    for root in search_roots:
        try:
            if root.is_symlink() or not root.is_dir():
                continue
            entries = sorted(root.glob("*.desktop"), key=lambda item: item.name)
        except OSError:
            continue
        for entry in entries:
            try:
                if entry.is_symlink() or not entry.is_file() or entry.stat().st_size > 256 * 1024:
                    continue
                section = ""
                for raw in entry.read_text(encoding="utf-8", errors="strict").splitlines():
                    line = raw.strip()
                    if line.startswith("[") and line.endswith("]"):
                        section = line[1:-1]
                    elif section == "Desktop Entry" and line.startswith("Icon="):
                        value = line.partition("=")[2].strip()
                        if value.endswith((".svg", ".png", ".xpm")):
                            value = value.rsplit(".", 1)[0]
                        if safe.fullmatch(value) and value not in known:
                            discovered.add(value)
                        break
            except (OSError, UnicodeError):
                continue
    for name in sorted(discovered, key=str.casefold):
        yield f"{name}.svg", name


def render_application_fallback(title: str, icon_name: str) -> bytes:
    """Create a unique Arcana shield sigil for an otherwise unthemed installed app."""
    lowered = icon_name.casefold()
    if any(word in lowered for word in ("audio", "music", "sound", "guitar", "reaper", "pipewire")):
        symbol = "audio"
    elif any(word in lowered for word in ("video", "camera", "capture", "obs")):
        symbol = "video"
    elif any(word in lowered for word in ("browser", "firefox", "chrom", "web")):
        symbol = "web"
    elif any(word in lowered for word in ("terminal", "console", "shell", "kitty")):
        symbol = "terminal"
    elif any(word in lowered for word in ("game", "steam", "heroic", "prism", "play")):
        symbol = "game"
    elif any(word in lowered for word in ("archive", "zip", "compress")):
        symbol = "archive"
    elif any(word in lowered for word in ("settings", "control", "config", "preferences")):
        symbol = "preferences"
    elif any(word in lowered for word in ("image", "photo", "picture", "graphics")):
        symbol = "image"
    else:
        symbol = "crest"
    base = render_svg(title, symbol).decode("utf-8")
    mark = "".join(character for character in icon_name if character.isalnum())[:2].upper() or "A"
    glyph = f'<text x="128" y="151" text-anchor="middle" font-family="serif" font-size="34" font-weight="bold" fill="#d9d5d7" stroke="#0a0b0e" stroke-width="1.5">{escape(mark)}</text>'
    anchor = "<path d=\"m113 232 15-9 15 9\""
    # Add the app-specific monogram inside the same Arcana escutcheon.
    return base.replace(anchor, glyph + anchor, 1).encode("utf-8")
