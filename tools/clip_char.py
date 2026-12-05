import re,sys,subprocess,tempfile,pathlib
t=pathlib.Path(sys.argv[1],"02_characters.md").read_text(encoding="utf-8")
blocks=re.findall(r"```text\n(.+?)\n```",t,re.S)
p=blocks[int(sys.argv[2])-1]
f=pathlib.Path(tempfile.gettempdir())/"flow_prompt.txt"; f.write_text(p,encoding="utf-8")
subprocess.run(["powershell","-NoProfile","-Command",f"Get-Content -Raw -Encoding utf8 '{f}' | Set-Clipboard"],check=True)
print(p[:60])
