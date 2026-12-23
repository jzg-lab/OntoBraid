"""Second handoff trial. Present an explicit status and its supporting text.
A status is visible to the model. The model still chooses every returned field.
"""

import sys
from pathlib import Path
from guarded import run
from lab import W


def proposal(text):
    # A policy about exceptions needs evidence for what was excluded too.
    addition = """
_base_review = review
def review(question, target, day, history):
    result = _base_review(question,target,day,history)
    match = re.search(r'仅在它在可(.+?)的范围内时实读', question)
    if match and result['判断'] == YES:
        visible = effective(history,day)
        ids = set(result['依据'])
        ids.update(i for i,_ in Review(visible).select(r'(.+?)不允许'+re.escape(match[1])))
        result['依据'] = ''.join(e['编号'] for e in visible if e['编号'] in ids)
    return result
"""
    return text + addition


if __name__ == "__main__":
    run(
        W,
        Path(__file__).with_name("validity.py"),
        sys.argv[1],
        int(sys.argv[2]),
        shape=proposal,
        report_only=True,
    )
