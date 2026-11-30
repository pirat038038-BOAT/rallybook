"""Explicit reviewed cross-provider match mappings; no fuzzy automatic joins."""
from collections import Counter

def map_prices(quotes, fixtures, aliases=()):
    ids={m["id"] for m in fixtures}
    mapping={}
    for row in aliases:
        foreign=row.get("external_match_id")
        target=row.get("match_id")
        reverse=row.get("reverse_sides",False)
        if not isinstance(foreign,str) or not foreign or not isinstance(target,str) or target not in ids or type(reverse) is not bool:
            raise ValueError("Invalid match mapping")
        if foreign in ids and (foreign!=target or reverse):
            raise ValueError("Mapping shadows canonical fixture")
        value=(target,reverse)
        if foreign in mapping and mapping[foreign]!=value:
            raise ValueError("Ambiguous match mapping")
        mapping[foreign]=value
    result=[]
    counts=Counter()
    for quote in quotes:
        if not isinstance(quote,dict):
            counts["invalid"]+=1
            continue
        external=quote.get("match_id")
        if not isinstance(external,str):
            counts["invalid"]+=1
            continue
        if external in ids:
            result.append(dict(quote))
            counts["direct"]+=1
            continue
        if external not in mapping:
            counts["unmapped"]+=1
            continue
        target,reverse=mapping[external]
        q=dict(quote,match_id=target)
        if reverse and q.get("side") in ("A","B"):
            q["side"]={"A":"B","B":"A"}[q["side"]]
        # Handicap line is always defined from canonical team A perspective.
        if reverse and q.get("market") in ("set_handicap","point_handicap"):
            from decimal import Decimal,InvalidOperation
            try:
                n=Decimal(str(q["line"]))
                if not n.is_finite(): raise ValueError("Invalid line")
                q["line"]=str(-n)
            except (KeyError,InvalidOperation,ValueError):
                counts["invalid"]+=1
                continue
        result.append(q)
        counts["mapped"]+=1
    return result,{k:counts[k] for k in ("direct","mapped","unmapped","invalid")}
