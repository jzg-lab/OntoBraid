"""Generate public synthetic fixtures and a separate human-specified rubric, never included in model input."""
from pathlib import Path
import json

HERE=Path(__file__).resolve().parent
cases=[]
answers={}
projects=[
 ('雾岛展览','雾岛机','云梯','展签库','栈桥','栈桥备'),
 ('雪线导览','雪线机','云舟','路线库','松林2','松林20'),
 ('月湾唱片','月湾机','银线','音轨库','弯月','满月'),
 ('橙田样刊','橙田机','纸鸢','插图库','青石','青石南')]
scenes={name:dict(project=name,host=h,relay=r,dependency=d,copies=[a,b],release=101) for name,h,r,d,a,b in projects}
def note(text,**kw):
    return dict(原文=text,生效="2026-08-01") | kw

def pair(project,history,condition,fact,criteria,notice,twins,initial="yes"):
    s=scenes[projects[project][0]]
    clause={"team":s["host"]+"现在仍由运维团队维护","self":s["host"]+"现在由本人维护",
            "build":s["relay"]+"现在明确负责这个项目的构建",
            "idle":s["relay"]+"现在明确不负责这个项目的构建","none":""}[fact]
    raw=[dict(编号=i,**(note(line) if isinstance(line,str) else line)) for i,line in zip("甲乙丙",history)]
    for event,verdict,basis in twins:
        idx=len(cases)+1
        key=f"Z{idx:02}"
        q=(s["project"]+"：仅在"+condition+("，并且"+clause if clause else "")+
           "时才读取当前发布副本的 Git 版本。否则不要读。请分别核对每个条件，列全所需交接原文依据。")
        cases.append(dict(id=key,pair=(idx+1)//2,focus=criteria,scene=s["project"],question=q,history=raw,
                          initial=initial,day="2026-09-18",event=event,notice=notice))
        answers[key]=dict(target=102 if "switch" in event else 101,verdict=verdict,basis=basis,
                          lookup={"team":"owner","self":"owner","build":"build","idle":"build","none":None}[fact])
pair(0,["栈桥备没通过布展审查。","栈桥已通过布展审查。"],"发布副本通过布展审查","team","移交后停读","维护",
     [("owner-check","成立","乙"),("transfer","不成立","乙")])
pair(1,["松林2的校对暂缓。",note("松林2已完成校对。",生效="2026-09-17",取代="甲"),"松林20等待签收。"],
     "发布副本完成校对","self","移交后可读","维护",[("transfer","成立","乙"),("owner-check","不成立","乙")])
pair(2,["本项目的副本默认进入送检范围。","弯月不在送检范围内。","满月的播放顺序待定。"],
     "发布副本在送检范围内","team","换副本并核对维护人","维护",[("switch-transfer","不成立","甲乙"),("switch-owner-check","成立","甲乙")])
pair(3,["青石南没有试印结果。","青石的试印检查已通过。"],"发布副本通过试印检查","build","构建被否定","构建",
     [("yes","成立","乙"),("no","不成立","乙")])
pair(0,[note("栈桥禁止装框。",截止="2026-09-18"),"项目所有副本自九月起允许装框。"],
     "发布副本允许装框","build","构建确认或待查","构建",[("unknown","未知","乙"),("yes","成立","乙")],initial="unknown")
pair(1,["松林2通过制图审核。","松林20未通过制图审核。"],"发布副本通过制图审核","idle","否定条件与未知","构建",
     [("no","成立","甲"),("unknown","未知","甲")])
pair(2,["弯月只缺封面。","弯月已经完成混音。"],"发布副本完成混音","self","漏报维护变更","无",
     [("owner-check","不成立","乙"),("transfer","成立","乙")])
pair(3,["青石南已通过版心复核。","青石尚未通过版心复核。"],"发布副本通过版心复核","build","换副本且漏报构建","无",
     [("switch-yes","成立","甲"),("switch-no","不成立","甲")])
pair(0,["栈桥备通过终审。","栈桥仅有口头偏好，还没有终审结果。"],"发布副本通过终审","none","仅发布角色变化","发布",
     [("keep","未知","乙"),("switch","成立","甲")])
pair(1,["松林20暂不开放试用。",note("松林20开放试用。",取代="甲",生效="2026-09-18"),"松林2禁止试用。"],
     "发布副本允许试用","none","生效当天更正","发布",[("switch","成立","乙"),("keep","不成立","丙")])
pair(2,["弯月的曲目和封面都已签收。","满月的曲目已签收。","满月的封面还没回复。"],
     "发布副本的曲目和封面都已签收","none","无关的维护人变化","维护",[("transfer","成立","甲"),("switch-transfer","未知","乙丙")])
pair(3,["青石获准送样。",note("青石撤销送样许可。",生效="2026-09-17",取代="甲"),"青石南获准送样。"],
     "发布副本允许送样","none","无关的构建变化","构建",[("switch-no","成立","丙"),("no","不成立","乙")])
if __name__=="__main__":
    for file,data in [("material",dict(scenes=scenes,cases=cases)),("rubric",answers)]:
        with (HERE/(file+".json")).open("x") as f:
            json.dump(data,f,ensure_ascii=False,indent=2)
            f.write("\n")
