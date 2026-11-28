"""Isolated public image processing. No publication or application dependencies."""
import argparse
import hashlib
import io
import json
import pathlib
import warnings
from PIL import Image, ImageOps

PROFILES = {"hero": (1920,1080,180*1024), "sector": (1200,800,120*1024),
            "photo": (1200,800,120*1024), "illustration": (800,600,80*1024),
            "logo": (320,128,30*1024)}
MAX_INPUT = 2*1024*1024
MAX_PIXELS = 16_000_000

def encode(image, width, height, budget):
    copy = image.copy()
    copy.thumbnail((width,height), Image.Resampling.LANCZOS)
    for quality in (85,75,65,55,45):
        out = io.BytesIO()
        copy.save(out, format="WEBP", quality=quality, method=4)
        data = out.getvalue()
        if len(data) <= budget:
            return data, copy.size
    raise ValueError("Image cannot meet target budget without further review")

def process(source, output, kind):
    source, output = pathlib.Path(source), pathlib.Path(output)
    if kind not in PROFILES:
        raise ValueError("Unknown image profile")
    with source.open("rb") as stream:
        raw = stream.read(MAX_INPUT+1)
    if not raw or len(raw)>MAX_INPUT:
        raise ValueError("Invalid image size")
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        with Image.open(io.BytesIO(raw), formats=["PNG","WEBP"]) as image:
            if image.width*image.height>MAX_PIXELS or getattr(image,"n_frames",1)!=1:
                raise ValueError("Image dimensions or animation refused")
            image.verify()
        with Image.open(io.BytesIO(raw), formats=["PNG","WEBP"]) as image:
            image.load()
            oriented = ImageOps.exif_transpose(image)
            mode = "RGBA" if "A" in oriented.getbands() or "transparency" in oriented.info else "RGB"
            converted = oriented.convert(mode)
            clean = Image.new(mode, converted.size)
            clean.paste(converted)
    main, size = encode(clean,*PROFILES[kind])
    thumb, thumb_size = encode(clean,320,240,20*1024)
    output.mkdir(parents=False,exist_ok=False,mode=0o700)
    report={"status":"DRAFT","publication_authorized":False,"rights_review":"PENDING",
            "source_sha256":hashlib.sha256(raw).hexdigest(),"kind":kind,"files":[]}
    for name,data,dims in (("image.webp",main,size),("thumbnail.webp",thumb,thumb_size)):
        (output/name).write_bytes(data)
        report["files"].append({"name":name,"width":dims[0],"height":dims[1],"bytes":len(data),"sha256":hashlib.sha256(data).hexdigest()})
    (output/"report.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    return report

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("source")
    parser.add_argument("output")
    parser.add_argument("--kind",choices=PROFILES,required=True)
    args=parser.parse_args()
    print(json.dumps(process(args.source,args.output,args.kind),indent=2))
