# Re-run: python3 -I extract_ambit.py <factsheet.pdf>  -> prints top-5 holdings/sectors text block (layout is text-layer, top 5 only).
# Market-cap split is a bar chart: read the rendered page 1 image (labels 4 values, order Large/Mid/Small/Cash top-down reversed).
import sys, pymupdf
t = ''.join(p.get_text() for p in pymupdf.open(sys.argv[1]))
i = t.find('Top 5 Holdings'); print(t[i:i+300])
