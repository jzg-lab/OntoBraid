"""Second handoff trial. Present an explicit status and its supporting text.
A status is visible to the model. The model still chooses every returned field.
"""
import re,sys
from pathlib import Path
from guarded import run
from lab import W

def proposal(text):
    # A policy about exceptions needs evidence for what was excluded too.
    text=text.replace("return self.decide([(YES,[i]) for i,_ in default])",'''exceptions=self.select(r'(.+?)不允许'+purpose)
            return self.decide([(YES,[i]+[j for j,_ in exceptions]) for i,_ in default])''')
    return text

if __name__=='__main__':
    run(W,Path(__file__).with_name("validity.py"),sys.argv[1],int(sys.argv[2]),shape=proposal,report_only=True)
