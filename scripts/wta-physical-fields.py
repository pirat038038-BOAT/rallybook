"""Conservative physical-field extraction shared by WTA profile and retained feed imports."""
import re

def physical_fields(person):
    if not isinstance(person,dict):return {}
    out={}
    def measure(field,explicit,unit,codes,low,high):
        values=[]
        v=person.get(explicit)
        if type(v) in (int,float):values.append(v)
        raw=person.get(field)
        if isinstance(raw,str):
            m=re.fullmatch(r'\s*(\d+(?:\.\d+)?)\s*'+unit+r'\s*',raw,re.I)
            if m:values.append(float(m[1]))
        if isinstance(raw,dict):
            units=[str(raw[k]).upper() for k in ('unitCode','unitText') if raw.get(k)]
            if units and all(x in codes for x in units) and type(raw.get('value')) in (int,float):values.append(raw['value'])
        if values and all(low<=x<=high for x in values) and len(set(values))==1:return values[0]
        return None
    for k,field,unit,codes,lo,hi in [('heightCm','height','cm',('CM','CMT','CENTIMETER','CENTIMETRE'),100,250),('weightKg','weight','kg',('KG','KGM','KILOGRAM'),25,200)]:
        value=measure(field,k,unit,codes,lo,hi)
        if value is not None:out[k]=value
    return out
