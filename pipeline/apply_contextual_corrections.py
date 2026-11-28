"""Apply conservative context corrections to the Tapes 3–9 ASR drafts.

Run after build_remaining_transcripts.py. Rules are restricted by tape and time;
each changed passage retains its original machine text and edit provenance.
"""

import json
import re
from collections import Counter
from pathlib import Path

from build_remaining_transcripts import text_export


# tape, first second, last second, recognized words, editorial reading, basis
RULES = [
    # Established place names in the family archive.
    (3, 0, 2800, r"\b(?:Krasenwort|Krasnoborz|Karsenburg|Krasnoport|Krasenbord)\b", "Krasnobród", "established hometown"),
    (4, 0, 2800, r"\b(?:Krasnoborod|Krasnoyarsk|Carson Broad)\b", "Krasnobród", "established hometown"),
    (6, 0, 4100, r"\b(?:Krasnoborod|Krasnobor|Krasnobot|Krasnoborz)\b", "Krasnobród", "established hometown"),
    (3, 0, 2800, r"\b(?:Tom Shove|Tumshuf|tom-shof|Tom Shuff)\b", "Tomaszów", "established nearby town"),
    (4, 0, 2800, r"\b(?:Tomšov|Tomscher|Tom's Shelf)\b", "Tomaszów", "established nearby town"),
    (6, 0, 4100, r"\b(?:Tomshov|Tomshoff|Tom Shuff|Tomšov|Tomashov|Tomšev)\b", "Tomaszów", "established nearby town"),
    (8, 0, 3100, r"\bTomšev\b", "Tomaszów", "established nearby town"),
    (3, 0, 2800, r"\b(?:Zamesh|Samish|Samish)\b", "Zamość", "established regional town"),
    (6, 0, 4100, r"\b(?:Zamesh|Zarmisch|Zamsk|Samish|Zamask)\b", "Zamość", "established regional town"),
    (8, 2500, 2700, r"\bzamish\b", "Zamość", "regional town in marriage account"),
    (3, 1500, 1650, r"\bLundley\b", "Lublin", "same city named in adjacent passage"),
    (3, 220, 300, r"\bPrague\b", "Praga", "Warsaw district named in the same passage"),
    (3, 220, 300, r"\bCuny Island\b", "Coney Island", "New York amusement-park comparison"),
    # Wedding canopy is described explicitly on Tape 6.
    (3, 0, 2800, r"\bchippah\b", "chuppah", "Jewish wedding canopy"),
    (5, 0, 3800, r"\bchippah\b", "chuppah", "Jewish wedding canopy"),
    (6, 0, 4100, r"\bchippah\b", "chuppah", "Jewish wedding canopy"),
    (8, 0, 3100, r"\bchippah\b", "chuppah", "Jewish wedding canopy"),
    (6, 1080, 1160, r"\bhippo\b", "chuppah", "four-post canopy described immediately afterward"),
    (6, 1080, 1160, r"\btap water\b", "chuppah", "question asks what the canopy looks like"),
    # Tape 5 distinguishes the hereditary status (kohen) from Cohen/Cohn as surnames.
    (5, 465, 468, r"\bcould be a Koin but still not be a Koin\b", "could be a Cohen but still not be a kohen", "surname contrasted with priestly status"),
    (5, 469, 475, r"\bKoin\b", "Cohen", "surname being explained"),
    (5, 330, 880, r"\bcoins\b", "kohanim", "priestly family discussion"),
    (5, 330, 880, r"\bcoin\b", "kohen", "priestly family discussion"),
    (5, 330, 880, r"\bKoans\b", "kohanim", "priestly family discussion"),
    (5, 330, 880, r"\bKoan\b", "kohen", "priestly family discussion"),
    (5, 330, 880, r"\bKoin\b", "kohen", "priestly family discussion"),
    (5, 330, 880, r"\blaiv\b", "Levi", "Levites washing priests' hands"),
    (5, 330, 880, r"\bLevy\b", "Levi", "Levite title in religious discussion"),
    (5, 330, 880, r"\blivers\b", "Levites", "Levites washing priests' hands"),
    (5, 430, 438, r"\bdidn't mean that you would be a Cohn\b", "didn't mean that you would be a kohen", "surname contrasted with priestly status"),
    (5, 475, 485, r"\bcones\b", "Cohns", "surname contrasted with priestly descent"),
    (5, 525, 540, r"\bcone\b", "kohen", "priestly family discussion"),
    (5, 675, 688, r"\bKohn's\b", "kohen's", "daughter's exemption from firstborn redemption"),
    (5, 690, 735, r"\bPit and a Ben\b", "pidyon haben", "firstborn redemption named and timed in passage"),
    (5, 690, 735, r"\bpit in a bin\b", "pidyon haben", "firstborn redemption named and timed in passage"),
    (5, 705, 710, r"\bpit in a\b", "pidyon", "firstborn redemption split across two timed passages"),
    (5, 717, 718.5, r"\bbin\b", "haben", "firstborn redemption split across two timed passages"),
    (5, 330, 430, r"\bDeacon\b", "dukhenen", "priestly blessing with raised hands"),
    (5, 340, 430, r"\bDieren\b", "dukhenen", "priestly blessing after Levite handwashing"),
    (5, 340, 430, r"\btalus\b", "tallis", "prayer shawl covering the head"),
    (5, 110, 125, r"\bchlorine\b", "clothing", "dress and tailor discussion"),
    (5, 1060, 1080, r"\bmarry Seder\b", "marry Sadie", "Sadie identified in the next exchange"),
    (5, 890, 915, r"\bchurch\b", "shul", "Jewish mother going to prayer"),
    (5, 2850, 3000, r"\bchurch\b", "court", "unemployment hearing before a judge"),
    (5, 1450, 1490, r"\bpeace work\b", "piecework", "shoe factory pay by output"),
    (5, 1500, 1560, r"\bthe saw\b", "the sole", "shoe part stitched on a McKay machine"),
    (5, 1350, 1450, r"\bRewinken Street\b", "Rivington Street", "Lower East Side street with pushcarts"),
    (5, 2140, 2260, r"\bpetal leather\b", "patent leather", "shoe material"),
    (5, 2140, 2260, r"\bblunt hair\b", "blond hair", "physical description"),
    (5, 2180, 2250, r"\bpull out a hill\b", "pull out a heel", "shoe construction"),
    (5, 2140, 2500, r"\bhill shoes\b", "heel shoes", "shoe construction"),
    (5, 2140, 2500, r"\bhill slippers\b", "heel slippers", "shoe construction"),
    (5, 2140, 2500, r"\bhill slipper\b", "heel slipper", "shoe construction"),
    (5, 2250, 2550, r"\bhillshoes\b", "heel shoes", "shoe construction"),
    (5, 2250, 2600, r"\bhill shoes\b", "heel shoes", "shoe construction"),
    (5, 2250, 2310, r"\bhigh hills\b", "high heels", "shoe construction"),
    (5, 2140, 2500, r"\bmules without bags\b", "mules without backs", "backless shoe style"),
    (5, 2100, 2500, r"\bfarmer\b", "foreman", "shoe factory supervisor"),
    (5, 2460, 2560, r"\bfive of brothers\b", "Pfeiffer Brothers", "firm named immediately before"),
    (5, 2600, 3300, r"\bclock dissolved\b", "club dissolved", "dance club after marriages"),
    (5, 3100, 3350, r"\bMcShariff\b", "Max Scharf", "same person named later"),
    (5, 3100, 3350, r"\bMax Schau\b", "Max Scharf", "same person named later"),
    # Tape 3: local place names and ordinary concrete words resolved in context.
    (3, 430, 470, r"\bRussian-Turkish bed\b", "Russian-Turkish bath", "visit to a bathhouse"),
    (3, 1530, 1650, r"\bflowers\b", "flour", "mill used to make whiskey"),
    (3, 2420, 2490, r"\bhorse relishes\b", "horseradishes", "wild root gathered for food"),
    (3, 810, 950, r"\bstole my letter\b", "stole my leather", "shoemaking materials"),
    # Tape 4: the later exchange explicitly says nursing home.
    (4, 1360, 1540, r"\bnoise had come\b", "nursing home", "elder care account"),
    (4, 1714, 1717, r"\bnoise had come\b", "nursing home", "elder care account"),
    (4, 1399, 1402, r"\bnice.and.come\b", "nursing home", "elder care account"),
    (4, 1473, 1477, r"\bnice.and.come\b", "nursing home", "elder care account"),
    (4, 1500, 1540, r"\bice and clam\b", "nursing home", "elder care account"),
    (4, 120, 250, r"\bRoss\b", "Warsaw", "operation destination named repeatedly"),
    (4, 2200, 2300, r"\bHaider\b", "cheder", "child returning from Jewish school"),
    # Tape 6: the title is explained by the speaker's marriage restriction.
    (6, 3590, 3630, r"\bcoin\b", "kohen", "priestly marriage restriction"),
    (6, 3590, 3630, r"\bkoans\b", "kohanim", "priestly marriage restriction"),
    (6, 3590, 3630, r"\bkoan\b", "kohen", "priestly marriage restriction"),
    (6, 290, 330, r"\bshore\b", "shul", "men taken from synagogue on Shabbos"),
    (6, 1430, 1470, r"\bmade a lawn\b", "made a loan", "borrowing wedding expenses"),
    (6, 3920, 4000, r"\bvoid\b", "work", "effort of making a fire"),
    # Tape 7: shoe trade and payment terms recur across several recordings.
    (7, 0, 4100, r"\bpeace work\b", "piecework", "pay by number of shoes completed"),
    (7, 0, 4100, r"\bpiece work\b", "piecework", "pay by number of shoes completed"),
    (7, 1000, 2000, r"\bfarmer\b", "foreman", "shoe factory supervisor"),
    (7, 1000, 2000, r"\bsuper tender\b", "superintendent", "factory supervisor"),
    (7, 1000, 2000, r"\bnew less\b", "new lasts", "new shoe forms after style change"),
    (7, 1700, 1900, r"\bwooden less\b", "wooden lasts", "shoe forms described explicitly"),
    (7, 1700, 1900, r"\blust\b", "lasts", "shoe forms in factory bill"),
    (7, 1100, 1200, r"\bvoid\b", "work", "factory work allocation"),
    (7, 1250, 1370, r"\bKuniyaga\b", "Coney Island", "New York bathing destination"),
    (7, 2450, 2600, r"\bfactors\b", "factories", "manufacturers relocating to Pennsylvania"),
    (7, 1050, 1200, r"\bgrandma\b", "Mama", "wife's arrival from Europe"),
    # Tape 8 distinguishes factories from the finance company called a factor.
    (8, 1570, 1650, r"\bfactory\b", "factor", "lender defined in the next exchange"),
    (8, 1850, 2000, r"\bpeace work\b", "piecework", "shoe factory pay by output"),
    (8, 1000, 1150, r"\bfarmer\b", "foreman", "factory supervisor job"),
    (8, 1200, 1400, r"\bsuper tender\b", "superintendent", "factory supervisor"),
    (8, 1220, 1350, r"\blusts\b", "lasts", "shoe forms being resized"),
    (8, 300, 550, r"\bTriple East\b", "triple E's", "wide shoe sizes"),
    (8, 450, 475, r"\bDouble East\b", "double E's", "wide shoe sizes"),
    (8, 450, 475, r"\band East\b", "and E's", "shoe sizes listed with triple E's"),
    (8, 450, 475, r"\bAnd East\b", "And E's", "shoe sizes listed with triple E's"),
    (8, 1100, 1200, r"\bWooden Hills\b", "wooden heels", "shoe components sold by supplier"),
    (8, 2500, 2650, r"\bzamish\b", "Zamość", "established regional town"),
    # Tape 9 names the dybbuk and the Belzer Rebbe repeatedly in the opening.
    (9, 0, 25, r"\b(?:a baby|the baby)\b", "a dybbuk", "possession story, dybbuk identified in next passage"),
    (9, 20, 90, r"\bBells and Rabbits\b", "Belzer Rebbe", "same rabbi named in opening"),
    (9, 20, 90, r"\bBells of Rabban\b", "Belzer Rebbe", "same rabbi named in opening"),
    (9, 20, 90, r"\brabbit\b", "rabbi", "religious leader in the same account"),
]


def main():
    root = Path(__file__).resolve().parents[1]
    totals = Counter()
    for number in range(3, 10):
        path = root / "transcripts" / f"tape-{number}.json"
        data = json.loads(path.read_text())
        for segment in data["segments"]:
            if segment.get("contextual_corrections"):
                continue
            original = segment["text"]
            changes = []
            for tape, first, last, pattern, replacement, basis in RULES:
                if tape != number or not first <= segment["start"] < last:
                    continue
                def match_case(match):
                    if replacement in ("kohen", "kohanim", "kohen's"):
                        preceding = segment["text"][:match.start()].rstrip()
                        if not preceding or preceding.endswith((".", "?", "!")):
                            return replacement[0].upper() + replacement[1:]
                        return replacement
                    if match.group(0)[0].isupper() and replacement[0].islower():
                        return replacement[0].upper() + replacement[1:]
                    return replacement

                edited, count = re.subn(pattern, match_case, segment["text"], flags=re.IGNORECASE)
                if count:
                    segment["text"] = edited
                    changes.append({"from": pattern, "to": replacement, "basis": basis, "occurrences": count})
                    totals[number] += count
            if changes:
                segment["asr_original_text"] = original
                segment["contextual_corrections"] = changes
                segment["needs_review"] = True
                reasons = set(segment.get("review_reasons", []))
                reasons.add("contextual_correction_not_audio_verified")
                segment["review_reasons"] = sorted(reasons)
        if totals[number]:
            data["method"] += " Contextual corrections are recorded per passage and have not been verified against the audio."
            path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
            source_name = data["sources"][0]["track"]
            output = root / "tapes" / f"tape-{number}" / "transcript-draft.txt"
            output.write_text(text_export(number, source_name, "Whisper large-v3 with contextual corrections", data["segments"]))
        print(f"Tape {number}: {totals[number]} word or phrase corrections")


if __name__ == "__main__":
    main()
