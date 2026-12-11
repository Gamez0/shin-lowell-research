"""Stream a fixed Dolt revision; filter exact universe symbols outside SQL."""
import argparse
import csv
from hashlib import sha256
from pathlib import Path
import subprocess

from scripts.collect_u05 import atomic_json
from scripts.pilot_prices import REVISION


def digest(path):
    with path.open("rb") as f:
        return __import__("hashlib").file_digest(f,"sha256").hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--clone",type=Path,required=True)
    p.add_argument("--dolt",type=Path,required=True)
    p.add_argument("--start",default="2021-12-09",choices=("2021-12-09","2025-11-25"))
    a=p.parse_args()
    root=a.output
    root.mkdir(parents=True,exist_ok=True)
    universe=Path("data/u01/2026-12-09/universe.csv")
    symbols={r["ticker"] for r in csv.DictReader(universe.open())}
    # Provider spelling is verified separately; identity never follows a fuzzy symbol match.
    alternate={r.replace("-",".") for r in symbols if "-" in r}
    allowed=symbols|alternate
    end="2026-12-09"
    source=f"AS OF '{REVISION}'"
    queries={
        "symbols.csv":f"SELECT * FROM symbol {source}",
        "split.csv":f"SELECT act_symbol,ex_date,to_factor,for_factor FROM split {source} WHERE ex_date BETWEEN '2021-12-09' AND '{end}'",
        "dividend.csv":f"SELECT act_symbol,ex_date,amount FROM dividend {source} WHERE ex_date BETWEEN '2021-12-09' AND '{end}'",
        "history.csv":f"SELECT date,act_symbol,open,high,low,close,volume FROM ohlcv {source} WHERE date BETWEEN '{a.start}' AND '{end}'",
    }
    receipts={}
    for name,query in queries.items():
        path=root/name
        tmp=path.with_suffix(".tmp")
        count=0
        with (root/(name+".stderr")).open("w") as errors, tmp.open("w",newline="") as sink:
            with subprocess.Popen([str(a.dolt.resolve()),"sql","-r","csv","-q",query],cwd=a.clone,
                                  stdout=subprocess.PIPE,stderr=errors,text=True) as proc:
                read=csv.DictReader(proc.stdout)
                if read.fieldnames:
                    symbol_field="act_symbol"
                    writer=csv.DictWriter(sink,fieldnames=read.fieldnames)
                    writer.writeheader()
                    for row in read:
                        if row[symbol_field] in allowed:
                            writer.writerow(row)
                            count+=1
                code=proc.wait()
            if code==0 and not read.fieldnames:
                code=2
        receipts[name]=dict(revision=REVISION,query=query,exit=code,rows=count)
        if code==0:
            tmp.replace(path)
            receipts[name]["sha256"]=digest(path)
        atomic_json(root/"receipt.json",receipts)
        print(name,code,count,flush=True)
        if code:
            return code
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
