"""Henter Word-filen fra regjeringen.no for NOU-er, meldinger og proposisjoner som bare har tekst fra PDF.

Bruk: python3 -I verktoy/word_hent.py [--maks N]

Kudos har bare PDF-en. Word-filen gir tabellene riktig, så den legges i innboks/ med navnet fra
regjeringen.no, og verktoy/innboks.py gjør den om til tekst etterpå (med kontroll av ordtallet mot PDF-teksten).
Adressen til Word-filen følger PDF-adressen (…/pdfs/…pdfs.pdf blir …/docx/…docx.docx). Finnes den ikke,
leses dokumentsiden på regjeringen.no, og første lenke til en Word-fil eller en RTF-zip brukes.
Filene skrives aldri til repoet: jobben legger bare inn teksten. Navnene på filene som ble hentet,
står i word-hentet.txt, så jobben kan rydde bort de som ikke ble lest inn.

regjeringen.no/robots.txt tillater dokumentsidene og /contentassets/, men ikke /api/ eller adresser med ?uid
og ?bq. Skriptet bruker bare de tillatte adressene, med pause mellom kallene.
"""
import csv, os, re, sys, time, urllib.parse, urllib.request

ROT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INNBOKS = os.path.join(ROT, "innboks")
OVERSIKT = os.path.join(ROT, "dokumenter.tsv")
LISTE = os.path.join(ROT, "word-hentet.txt")
UA = "Mozilla/5.0 (offentlige dokumenter; Offallnor/offdocsfor)"
TYPER = ("NOU", "Melding til Stortinget", "Proposisjon til Stortinget")
VERT = "www.regjeringen.no"
MAKS_MB = 40
PAUSE = 2


def hent(url):
    """Innholdet, eller None ved 404 og andre feil (dokumentet blir da stående med PDF-teksten)."""
    if urllib.parse.urlsplit(url).hostname != VERT:
        return None
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=120) as r:
            if urllib.parse.urlsplit(r.geturl()).hostname != VERT:
                return None
            return r.read(MAKS_MB * 1024 * 1024 + 1)
    except Exception as e:
        if getattr(e, "code", None) != 404:
            print(f"  {type(e).__name__} {getattr(e, 'code', '')}: {url}", flush=True)
        return None
    finally:
        time.sleep(PAUSE)


def tillatt(url):
    """Bare filer under /contentassets/, ingen spørring (robots.txt)."""
    d = urllib.parse.urlsplit(url)
    return d.hostname == VERT and d.path.startswith("/contentassets/") and not d.query


def fra_dokumentsiden(side):
    """Første lenke til Word (docx) eller RTF-zip på dokumentsiden."""
    if not side or urllib.parse.urlsplit(side).hostname != VERT or "?" in side:
        return []
    html = hent(side)
    if not html:
        return []
    lenker = re.findall(r'href="([^"]+\.(?:docx|zip))"', html.decode("utf-8", "replace"))
    lenker = [urllib.parse.urljoin(side, x) for x in lenker]
    return sorted((x for x in lenker if tillatt(x)), key=lambda x: not x.endswith(".docx"))[:1]


def kandidater(rad):
    kilde = rad.get("kilde") or ""
    ut = []
    if tillatt(kilde) and "/pdfs/" in kilde and kilde.endswith("pdfs.pdf"):
        ut.append(kilde.replace("/pdfs/", "/docx/")[: -len("pdfs.pdf")] + "docx.docx")
    return ut


def main():
    maks = int(sys.argv[sys.argv.index("--maks") + 1]) if "--maks" in sys.argv else 20
    with open(OVERSIKT, encoding="utf-8") as f:
        rader = [r for r in csv.DictReader(f, delimiter="\t")
                 if r["type"] in TYPER and (r.get("tekstkilde") or "pdf") == "pdf"]
    os.makedirs(INNBOKS, exist_ok=True)
    hentet, uten = [], []
    for r in rader:
        if len(hentet) >= maks:
            break
        data, url = None, ""
        for url in kandidater(r):
            data = hent(url)
            if data:
                break
        if not data:
            for url in fra_dokumentsiden(r.get("side")):
                data = hent(url)
                if data:
                    break
        if not data or len(data) > MAKS_MB * 1024 * 1024:
            uten.append(r["tittel"])
            continue
        navn = os.path.basename(urllib.parse.urlsplit(url).path)
        if not re.fullmatch(r"[A-Za-z0-9._-]+\.(docx|zip)", navn):
            uten.append(r["tittel"])
            continue
        with open(os.path.join(INNBOKS, navn), "wb") as f:
            f.write(data)
        hentet.append(navn)
        print(f"  {r['tittel']}: {url} ({len(data) // 1024} kB)", flush=True)
    with open(LISTE, "w", encoding="utf-8") as f:
        f.write("".join(n + "\n" for n in hentet))
    print(f"Word-filer fra regjeringen.no: {len(hentet)} hentet, {len(uten)} uten Word-fil"
          + (f" ({', '.join(uten[:10])})" if uten else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
