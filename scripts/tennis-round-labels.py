"""Explicit round labels only; qualifying and main draw are distinct."""
import re

ROUNDS={'final':'F','semifinal':'SF','quarterfinal':'QF',
        **{f'round of {n}':f'R{n}' for n in (16,32,64,128)},
        **{f'{n}. round':f'{n}R' for n in range(1,5)}}
CANONICAL=frozenset(ROUNDS.values())|{'QUAL','RR','Q1','Q2','Q3','Q4',
    'Q-R16','Q-R32','Q-R64','Q-R128'}

def explicit_round_label(value):
    if not isinstance(value,str):return None
    label=' '.join(value.strip().lower().split())
    label=label.replace('–','-').replace('—','-')
    if label.upper() in CANONICAL:return label.upper()
    if label in ROUNDS:return ROUNDS[label]
    aliases={'quarter-final':'QF','quarter-finals':'QF','quarterfinals':'QF',
             'semi-final':'SF','semi-finals':'SF','semifinals':'SF',
             'first round':'1R','second round':'2R','third round':'3R','fourth round':'4R',
             '1st round':'1R','2nd round':'2R','3rd round':'3R','4th round':'4R',
             'round robin':'RR','round-robin':'RR','group stage':'RR'}
    if label in aliases:return aliases[label]
    if label in ('qualification','qualifying'):return 'QUAL'
    match=re.fullmatch(r'(?:qualification|qualifying) (?:round )?([1-4])',label)
    if not match:match=re.fullmatch(r'([1-4])\.? (?:qualification|qualifying) round',label)
    if match:return 'Q'+match[1]
    match=re.fullmatch(r'(1st|2nd|3rd|4th) (?:qualification|qualifying) round',label)
    if match:return 'Q'+match[1][0]
    # Source uses "Qualification - 1. round" as well as Q-R16.
    # Never translate a qualifying round of 16 into a main draw R16.
    match=re.fullmatch(r'(?:qualification|qualifying)\s*[-:]\s*(.+)',label)
    if match:
        suffix=match[1]
        code=ROUNDS.get(suffix) or aliases.get(suffix) or suffix.upper()
        if re.fullmatch(r'[1-4]R',code):return 'Q'+code[0]
        if re.fullmatch(r'R(?:16|32|64|128)',code):return 'Q-'+code
    return None
