"""Require a model-chosen verbatim condition token before a conditional read.

A literal witness is necessary in this treatment, not sufficient for correctness.
The condition extractor never sees the graph. There is no list of domains,
allowed phrases or categories. This is an experimental harness only.
"""
import re

from focus import (WRITE, LOCAL, ask, choices, consult, execute, local_context,
                   preserve, run, shape, TEXT)


def new_object(client,port,question,turns):
    material=question[len(WRITE):]
    identity=ask(port,turns,
        "这段资料涉及哪件具体物品？name 只摘抄原文的物品名称，无法确定填未知。entity 自行填写类型。",
        material,shape(name=TEXT,entity=TEXT),100)
    if identity["name"] not in material or identity["name"]=="未知":
        return "no_literal_name",""
    saved=client.call("write_knowledge",evidence="本次用户指定留存的交接资料",changes=[
        dict(op="entity",id="$new",name=identity["name"],entity=identity["entity"]),
        dict(op="note",object="$new",text=material)])
    if not saved.get("written"):
        return "write_failed",""
    end=client.call("finish",outcome="complete")
    if end.get("outcome")!="completed":
        return "finish_failed",""
    return "answered","已登记 "+identity["name"]+" 及交接资料。"


def witness(port,question,target,evidence,turns):
    system=("用户要求有条件地读取。摘出先决条件中必须获准的那项用途，"
            "只取原文里最短的动词短语，不包含主语和许可措辞。找不到填未知。")
    key=ask(port,turns,system,question,shape(term=TEXT),90)["term"]
    sentences=[s for s in re.split(r"[。！？\n]",evidence) if s.strip() and target in s]
    if key=="未知" or key not in question or not any(key in s for s in sentences):
        return "未知"
    prompt="资料全文\n"+evidence+"\n只核对「"+target+"」。资料中明确允许该对象用于「"+key+"」吗？"
    system=("仅按提供资料判断指定对象的使用条件。可以表示明确允许，"
            "不可以表示禁止或已撤回，未提及或有歧义用未知。")
    result=ask(port,turns,system,prompt,shape(verdict=choices(["可以","不可以","未知"])),90)
    return {"可以":"成立","不可以":"不成立","未知":"未知"}[result["verdict"]]


def agent(port,client,question,role):
    turns=[]
    status,text="error",""
    try:
        context,refs=local_context(client,question,role)
        if role=="writer":
            assert question.startswith(WRITE)
            status,text=(preserve(client,port,question,context,refs,turns) if refs else
                         new_object(client,port,question,turns))
        elif role=="action":
            status,text=execute(client,port,question,context,refs,turns,witness)
        else:
            status,text=consult(client,port,question,context,refs,turns)
    except (KeyError,TypeError,ValueError,RuntimeError,OSError) as exc:
        status="error_"+type(exc).__name__
    if status!="answered" and client.trace and client.trace[-1]["tool"]!="finish":
        client.call("finish",outcome="incomplete")
    return dict(model=LOCAL,question=question,answer=text,status=status,turns=turns,trace=client.trace,
                tools=[t["name"] for t in client.tools])


if __name__=="__main__":
    run(__file__,agent,"witness")
