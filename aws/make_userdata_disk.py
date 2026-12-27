"""Builds aws/userdata_disk.sh: one self-contained EC2 user-data script (limit 16 KB) carrying the disk
solver, its test script, the expected small-n output and driver_disk.sh. Usage: py -3.11 make_userdata_disk.py"""
import base64, gzip, hashlib, io, os, tarfile
here = os.path.dirname(os.path.abspath(__file__))
buf = io.BytesIO()
with tarfile.open(fileobj=buf, mode="w") as tar:
    for path, name in [("../catchup_layers_disk.py", "catchup_layers_disk.py"), ("../catchup_layers_disk_test.py", "catchup_layers_disk_test.py"),
                       ("expected_small.txt", "aws/expected_small.txt"), ("driver_disk.sh", "driver_disk.sh")]:
        data = open(os.path.join(here, path), "rb").read().replace(b"\r\n", b"\n")
        if name == "catchup_layers_disk.py": print("solver sha256 with LF endings:", hashlib.sha256(data).hexdigest())
        info = tarfile.TarInfo(name); info.size = len(data); info.mode = 0o755
        tar.addfile(info, io.BytesIO(data))
blob = base64.b64encode(gzip.compress(buf.getvalue(), 9, mtime=0)).decode()
out = "#!/bin/bash\nshutdown -h +360\nmkdir -p /work && cd /work\nbase64 -d <<'B64' | gunzip | tar -x\n" + \
      "\n".join(blob[i:i + 120] for i in range(0, len(blob), 120)) + \
      "\nB64\nif [ -s /work/driver_disk.sh ]; then nohup bash /work/driver_disk.sh > /work/driver.out 2>&1 & else echo CATCHUP-UNPACK-FAILED > /dev/console; shutdown -c; shutdown -h +5; fi\n"
open(os.path.join(here, "userdata_disk.sh"), "w", newline="\n").write(out)
print(len(out), "bytes (limit 16384)")
