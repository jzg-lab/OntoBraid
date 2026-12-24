"""Format-control replication. Reuse the exact same scene, question and turn path."""
import argparse
import json
import sys
from unittest.mock import patch
import trial
from trial import p, HERE, continuity

SCHEMA = {"type":"json_schema","json_schema":{"name":"choice","strict":True,"schema":continuity.SCHEMA}}
CONTROL = trial.CONFIG.copy()
CONTROL.update(response_format=SCHEMA)
REQUIRED = ('\n输出格式为 JSON。只输出两个字符串字段，不解释。'
            '示意结构 {"判断":"<选择>","依据":"<编号组合>"}。'
            '判断限定为成立、不成立、未知。依据限定为无、甲、乙、丙、甲乙、甲丙、乙丙、甲乙丙。')
ORIGINAL = trial.fingerprint


def version(bank):
    src = ORIGINAL(bank)
    src["runner"] = p.fingerprint([src["runner"],p.sha(HERE/"strict.py")])
    return src


def strict_query(send, model, msgs, turn):
    # Collect only shape information on invalid responses. Never log raw generations.
    def inspect(body):
        data = send(body)
        try:
            value = data["choices"][0]["message"]["content"]
            turn["response_chars"] = len(value or "")
            parsed = json.loads(value)
            turn["shape"] = ("invalid_keys" if not isinstance(parsed,dict) or set(parsed)!=set(continuity.OPTIONS)
                             else "invalid_values" if any(parsed[k] not in v for k,v in continuity.OPTIONS.items())
                             else "valid")
        except (KeyError,IndexError,ValueError,TypeError):
            turn["shape"] = "not_json"
        return data
    return BASE_QUERY(inspect,model,msgs,turn)


BASE_QUERY = trial.query


def context():
    return patch.multiple(trial,CONFIG=CONTROL,FORMAT=REQUIRED,query=strict_query,fingerprint=version)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("tag")
    parser.add_argument("models",nargs="+",choices=trial.MODELS)
    parser.add_argument("--repeat",type=int,choices=[1,2,3],default=1)
    args = parser.parse_args()
    with context():
        trial.run(args.tag,args.models,args.repeat)
