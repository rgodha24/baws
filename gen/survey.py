import ref; ref.setup()
import awscli, collections, sys
from awscli.clidriver import create_clidriver, ServiceCommand, ServiceOperation
from awscli.arguments import *
import botocore; print(botocore.__file__, awscli.__version__)
d=create_clidriver([])
ct=d.subcommand_table
kinds=collections.Counter(); custom_top=[]; svc=0; ops=0
argk=collections.Counter(); ex=collections.defaultdict(list); custom_ops=[]
protos=collections.Counter()
for name,cmd in ct.items():
    if type(cmd) is not ServiceCommand:
        custom_top.append((name,type(cmd).__name__)); continue
    svc+=1
    protos[cmd.service_model.resolved_protocol if hasattr(cmd.service_model,'resolved_protocol') else cmd.service_model.metadata['protocol']]+=1
    for on,op in cmd.subcommand_table.items():
        if type(op) is not ServiceOperation:
            custom_ops.append((name,on,type(op).__module__.replace('awscli.customizations.','')+'.'+type(op).__name__)); continue
        ops+=1
        for an,a in op.arg_table.items():
            k=type(a).__module__.replace('awscli.','')+'.'+type(a).__name__
            argk[k]+=1
            if len(ex[k])<4: ex[k].append(f'{name}.{on}.{an}')
print('services',svc,'ops',ops,protos)
print('custom top',custom_top)
print('custom ops',len(custom_ops)); 
for c in custom_ops: print('  ',*c)
for k,n in argk.most_common(): print(n,k,ex[k])
