"""Private, ephemeral downloads. Never execute repository code or reuse an unchecked file."""
import hashlib
from pathlib import Path
import time
import urllib.request
from urllib.parse import urlsplit
import os

class PublicRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        parsed=urlsplit(newurl)
        if parsed.scheme!="https" or not (parsed.hostname=="huggingface.co" or parsed.hostname.endswith((".huggingface.co",".hf.co"))):
            raise ValueError("Unexpected model redirect")
        return super().redirect_request(req,fp,code,msg,headers,newurl)


def receive(model,check):
    root,revision,files=model
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),PublicRedirect())
    assert Path.cwd().is_relative_to("/workspace") and len(revision)==40
    free=os.statvfs(".")
    assert free.f_bavail*free.f_frsize>sum(item[1] for item in files.values())+2*1024**3
    for target,(source,size,expected) in files.items():
        check()
        url="https://huggingface.co/"+root+"/resolve/"+revision+"/"+source+"?download=true"
        digest=hashlib.sha256()
        with opener.open(url,timeout=30) as reply, open(target,"xb") as out:
            if reply.status!=200:
                raise ValueError("Partial download")
            while chunk:=reply.read(1024**2):
                check()
                if out.tell()+len(chunk)>size:
                    raise ValueError("Invalid weight size")
                digest.update(chunk)
                out.write(chunk)
            if out.tell()!=size or digest.hexdigest()!=expected:
                raise ValueError("Invalid checkpoint")
