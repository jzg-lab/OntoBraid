"""Verify one immutable report edition without treating later batches as part of it."""
import argparse
import sys

from analysis_report import report
import protocol as p


def inventory(summary):
    # The per-run manifests cover every individual record, raw or compressed.
    # Keep their hashes here so replacing a whole run also changes this edition.
    paths=[p.HERE/name for name in ("findings.json","Cargo.toml","Cargo.lock","测试实验室.command")]
    for pattern in ("*.py","*.rs","plan-*.json","studies/*.json","bank/*.json","admin/*","figures/*.png"):
        paths.extend(f for f in p.HERE.glob(pattern) if f.is_file())
    for tag,digest in summary["original_seals"].items():
        path=p.directory(tag)/"evidence.sha256"
        p.check(p.sha(path)==digest, "批次摘要改变 "+tag)
        paths.append(path)
        paths.extend((p.HERE/"revisions").glob("*/"+tag+".json"))
    p.check(len(set(paths))==len(paths),"清单中有重复文件")
    return sorted(paths)


def create_manifest(summary):
    body=[]
    for path in inventory(summary):
        p.check(not path.is_symlink() and path.resolve().is_relative_to(p.HERE), "归档路径不正确")
        body.append(p.sha(path)+"  "+str(path.relative_to(p.HERE))+"\n")
    return "".join(body)


def verify_manifest(manifest):
    rows=manifest.read_text().splitlines()
    names=set()
    for line in rows:
        digest,name=line.split("  ",1)
        path=p.HERE/name
        p.check(name not in names and not path.is_symlink() and path.resolve().is_relative_to(p.HERE)
                and p.sha(path)==digest, "报告版本与清单不符 "+name)
        names.add(name)
    p.check("findings.json" in names,"报告不在清单里")
    return names


def main():
    parser=argparse.ArgumentParser(description="核对本次报告的原件和清单，不会把后来新跑的题混入旧结论。")
    parser.add_argument("--seal",action="store_true",help="首版核实后封存一次，已有清单不能覆盖")
    args=parser.parse_args()
    manifest=p.HERE/"evidence.sha256"
    if args.seal:
        p.check(not manifest.exists(),"已有档案，不可覆盖")
    else:
        names=verify_manifest(manifest)
    summary=p.read(p.HERE/"findings.json")
    for tag in summary["original_seals"]:
        result=p.load_run(tag)
        p.check(result["finish"]["source_unchanged"] and not result["metrics"]["stability"].get("error"),
                "存在未解决的实验异常 "+tag)
    p.check(report()==summary,"汇总与批次不符")
    if args.seal:
        with manifest.open("x",encoding="utf8") as f:
            f.write(create_manifest(summary))
        names=verify_manifest(manifest)
    p.check(all("runs/"+tag+"/evidence.sha256" in names for tag in summary["original_seals"]),
            "清单缺少批次")
    print(len(names),"份清单条目",summary["batches"],"批",summary["attempts"],"次尝试，原件与复算一致。")
    return 0


if __name__=="__main__":
    try:
        sys.exit(main())
    except (KeyError,OSError,ValueError,TypeError) as exc:
        print("复核未完成",exc,file=sys.stderr)
        sys.exit(2)
