# Zohar's spoken answers to MEMO-INTERVIEW.md (Dec 8, 2026)

Source: dictated by Zohar into the working thread on Dec 8, 2026, about 9:53 pm PT. These are his own words, with
punctuation and dictation spellings cleaned up (for example "Rain" → "Rayne"). Questions he answered with "I'm not
sure, maybe you can tell me" are left out, so nothing here was written for him. He can re-record any section and
rebuild the PDF with `python3 evals/build_memo_pdf.py --transcript memo/ZOHAR-VOICE-2026-12-08.md --share-url <url>`.

## Section 1 · The Product

Why one AI box and the rest plain Python: because you want real Python to test numbers. You don't want an AI to hallucinate.

Tool use and persistent version state matter because you have a timeline and a fallback if things go bad, as well as a catalog of all the different versions. The tools are good because it is able to measure the models.

## Section 2 · The Engineering Investigation

Green doesn't always mean it's working.

When I saw 21 out of 23 or 23 out of 23, it's alarming, because you don't want the first thing you built to be all green. That usually means it's not working.

## Section 3 · The Product Reflection

As the architect, that audit showed me that this can help me find regressions in modeling with AI agents.

Finding 1, the trash room: it is right, and I'll change it. I think I even changed the trash chute when it told me about it.

Finding 2, the height: accept. I accepted the height because Rayne, my professor, didn't really care about it.

Finding 3, the open-air room: accept.

Finding 4, the total units: it's 46 because we took over Parcel D. Page 2 of the brief says using Parcel D requires 6 more, so 40 plus 6. It was part of the brief, so that finding was wrong. It is a false alarm by the tool, and marking the tool wrong is great for my demo.

## Section 4 · Next Steps (dictated Dec 9, 2026)

So what's limited right now is that when I type in something like Building D only, the engine doesn't actually know how to filter the building or floor. It still checks all the bedrooms across both buildings. Fixing it is important because in a real studio, you constantly check rules for one building or one floor, not the whole site at once. So moving that filtering straight into the main Python engine fixes that properly instead of patching it on the UI.
