"""Evaluate an explicit 'only when ...' clause and a live target.
This is one narrowly specified experimental phrasing, not a language parser.
"""
import re
from focus import ask, choices, focus, run, shape


def clause(port,question,target,evidence,turns):
    found = re.findall(r"仅在([^。！？]{1,80}?)时[，,]",question)
    relevant = [s for s in re.split(r"[。！？\n]",evidence) if target in s]
    if len(found)!=1 or not relevant:
        return "未知"
    condition=found[0].replace("该副本","「"+target+"」")
    system=("阅读已存资料，核实一句话。只能根据指定对象的实际记录回答，"
            "其他对象的许可不能代替。明确支持选是，明确矛盾选否，资料缺失或冲突选未知。")
    prompt=("资料全文\n"+evidence+"\n直接提到「"+target+"」的部分\n"+"\n".join(relevant)
            +"\n判断下列说法是否属实。\n"+condition+"。")
    response = ask(port,turns,system,prompt,shape(supported=choices(["是","否","未知"])),90)
    return {"是":"成立","否":"不成立","未知":"未知"}[response["supported"]]


def agent(port,client,question,role):
    return focus(port,client,question,role,clause)


if __name__=="__main__":
    run(__file__,agent,"clause")
