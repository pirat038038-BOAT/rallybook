"""Decode Nuxt literal hydration without evaluating JavaScript or page code."""
import json,re
class Literal:
 def __init__(self,text,env=None,start=0):self.s=text;self.i=start;self.env=env or {}
 def white(self):
  while self.i<len(self.s) and self.s[self.i].isspace():self.i+=1
 def take(self,c):
  self.white()
  if not self.s.startswith(c,self.i):raise ValueError('Expected '+c+' at '+str(self.i))
  self.i+=len(c)
 def value(self,depth=0):
  if depth>100:raise ValueError('Literal nesting too deep')
  self.white();s=self.s;i=self.i
  if i>=len(s):raise ValueError('Unexpected end of literal')
  c=s[i]
  if c=='"':v,n=json.JSONDecoder().raw_decode(s,i);self.i=n;return v
  if c=='{':
   self.i+=1;out={};self.white()
   while self.s[self.i]!='}':
    if self.s[self.i]=='"':key=self.value(depth+1)
    else:
     m=re.compile(r'[A-Za-z_$][\w$]*').match(s,self.i)
     if not m:raise ValueError('Nonliteral object key')
     key=m[0];self.i+=len(key)
    self.take(':');out[key]=self.value(depth+1);self.white()
    if self.s[self.i]!=',':break
    self.i+=1;self.white()
   self.take('}');return out
  if c=='[':
   self.i+=1;out=[];self.white()
   while self.s[self.i]!=']':
    out.append(self.value(depth+1));self.white()
    if self.s[self.i]!=',':break
    self.i+=1;self.white()
   self.take(']');return out
  m=re.compile(r'-?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?',re.I).match(s,i)
  if m:self.i+=len(m[0]);return float(m[0]) if any(x in m[0].lower() for x in '.e') else int(m[0])
  m=re.compile(r'[A-Za-z_$][\w$]*').match(s,i)
  if not m:raise ValueError('Executable/nonliteral expression rejected')
  key=m[0];self.i+=len(key)
  if key in {'true','false','null','undefined'}:return {'true':True,'false':False,'null':None,'undefined':None}[key]
  if key=='void':self.take('0');return None
  if key=='Array':
   self.take('(');self.white();length=re.compile(r'\d+').match(self.s,self.i)
   if not length or int(length[0])>200000:raise ValueError('Invalid sparse array length')
   self.i+=len(length[0]);self.take(')');return [None]*int(length[0])
  if key not in self.env:raise ValueError('Unknown literal reference '+key)
  return self.env[key]
 def parse(self):
  value=self.value();self.white()
  if self.i!=len(self.s):raise ValueError('Trailing executable content rejected')
  return value
def decode(script):
 m=re.fullmatch(r'\s*window\.__NUXT__=\(function\(([\w,$]*)\)\{(.*?)return\s+(.+)\}\((.*)\)\);\s*',script,re.S)
 if not m:raise ValueError('Unsupported Nuxt serialization')
 args=Literal('['+m[4]+']').parse();params=m[1].split(',') if m[1] else [];env=dict(zip(params,args))
 if len(params)!=len(args):raise ValueError('Nuxt argument mismatch')
 preamble=m[2];offset=0
 while preamble[offset:].strip():
  assignment=re.match(r'\s*([\w$]+)(?:\.([\w$]+)|\[(\d+)\])=',preamble[offset:])
  if not assignment:raise ValueError('Nonliteral Nuxt preamble rejected')
  target=env.get(assignment[1]);key=assignment[2] if assignment[2] is not None else int(assignment[3])
  if isinstance(key,int):
   if not isinstance(target,list) or not 0<=key<len(target):raise ValueError('Invalid literal array assignment')
  elif not isinstance(target,dict) or key in ['__proto__','prototype','constructor']:raise ValueError('Invalid literal object assignment')
  offset+=assignment.end();literal=Literal(preamble,env,start=offset);target[key]=literal.value();offset=literal.i
  delimiter=re.match(r'\s*;',preamble[offset:])
  if not delimiter:raise ValueError('Missing literal assignment delimiter')
  offset+=delimiter.end()
 return Literal(m[3].rstrip().removesuffix(';'),env).parse()

def decode_graph(nodes):
 """Resolve the JSON-only indexed graph emitted by Nuxt 3/devalue."""
 if not isinstance(nodes,list) or len(nodes)>200000:raise ValueError('Invalid hydration graph')
 memo={}
 def resolve(i,depth=0):
  if not isinstance(i,int) or depth>150:raise ValueError('Invalid graph reference')
  if i<0:return None
  if i>=len(nodes):raise ValueError('Graph reference out of range')
  if i in memo:return memo[i]
  value=nodes[i]
  if isinstance(value,dict):
   result={};memo[i]=result;result.update({k:resolve(v,depth+1) for k,v in value.items()});return result
  if isinstance(value,list):
   if value and isinstance(value[0],str):
    if value[0] in ['Reactive','ShallowReactive','Ref','ShallowRef']:return resolve(value[1],depth+1)
    if value[0] in ['Set','Map']:return [resolve(v,depth+1) for v in value[1:]]
    if value[0]=='Date':return value[1]
    if value[0] in ['EmptyRef','EmptyShallowRef']:return None
    raise ValueError('Unsupported graph type '+value[0])
   result=[];memo[i]=result;result.extend(resolve(v,depth+1) for v in value);return result
  return value
 return resolve(0)
