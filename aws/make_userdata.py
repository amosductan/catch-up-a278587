"""Builds aws/userdata.sh: one self-contained EC2 user-data script (limit 16 KB) carrying both
layered solvers, the expected small-n output and the driver. Usage: py -3.11 make_userdata.py"""
import base64, gzip, io, os, tarfile
here = os.path.dirname(os.path.abspath(__file__))
buf = io.BytesIO()
with tarfile.open(fileobj=buf, mode="w") as tar:
    for path, name in [("../catchup_layers.py", "catchup_layers.py"), ("../catchup_layers_check.py", "catchup_layers_check.py"),
                       ("expected_small.txt", "expected_small.txt"), ("driver.sh", "driver.sh")]:
        data = open(os.path.join(here, path), "rb").read().replace(b"\r\n", b"\n")
        info = tarfile.TarInfo(name); info.size = len(data); info.mode = 0o755
        tar.addfile(info, io.BytesIO(data))
blob = base64.b64encode(gzip.compress(buf.getvalue(), 9, mtime=0)).decode()
out = "#!/bin/bash\nshutdown -h +2340\nmkdir -p /work && cd /work\nbase64 -d <<'B64' | gunzip | tar -x\n" + \
      "\n".join(blob[i:i + 120] for i in range(0, len(blob), 120)) + \
      "\nB64\nif [ -s /work/driver.sh ]; then nohup bash /work/driver.sh > /work/driver.out 2>&1 & else echo CATCHUP-UNPACK-FAILED > /dev/console; shutdown -c; shutdown -h +5; fi\n"
open(os.path.join(here, "userdata.sh"), "w", newline="\n").write(out)
print(len(out), "bytes (limit 16384)")
