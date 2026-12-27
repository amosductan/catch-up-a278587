"""Checks for catchup_layers_disk.py. Run: py -3.11 catchup_layers_disk_test.py [scratch folder]

1. Known answers: n = 3..26 against aws/expected_small.txt, under four different layouts and codecs.
2. Stop and resume: kill the solver twice in the middle of a subset size, resume, compare with the logged n = 27.
3. Controls that must fail: resuming with a different setting, and resuming over a damaged group file.
Prints PASS or FAIL per check and exits non-zero on any FAIL. Takes a few minutes. zstd and lz4 are skipped
(and reported as skipped) when their packages are not installed.
"""
import glob, importlib.util, os, re, shutil, subprocess, sys, tempfile, time

here = os.path.dirname(os.path.abspath(__file__))
solver = os.path.join(here, "catchup_layers_disk.py")
scratch = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="catchup_disk_test_")
expected = {int(l.split()[0][2:]): l.strip() for l in open(os.path.join(here, "aws", "expected_small.txt"))}
N27 = "n=27 value=0 best_first_moves=[" + ", ".join(str(i) for i in range(1, 28)) + "]"   # layers_check_21_30.log
failed = []


def report(name, ok, note=""):
    print(("PASS " if ok else "FAIL ") + name + (" | " + note if note else ""), flush=True)
    if not ok:
        failed.append(name)


def have(codec):
    return codec in ("none", "zlib") or importlib.util.find_spec({"zstd": "zstandard", "lz4": "lz4"}[codec]) is not None


def results(ns, *opts):
    r = subprocess.run([sys.executable, solver, *map(str, ns), "--scratch", scratch, *opts], capture_output=True, text=True)
    return {int(l.split()[0][2:]): re.sub(r" seconds.*", "", l) for l in r.stdout.splitlines() if l.startswith("n=")}, r


for ns, top, low, workers, codec in [(range(3, 27), 6, 5, 2, "zlib"), (range(3, 27), 0, 13, 1, "none"),
                                     (range(14, 21), 10, 2, 2, "zstd"), (range(19, 25), 9, 9, 2, "lz4")]:
    name = f"known answers n={ns[0]}..{ns[-1]} top-bits {top} low-bits {low} {codec}"
    if not have(codec):
        print("SKIP " + name + " | package not installed", flush=True)
        continue
    got, _ = results(ns, "--top-bits", str(top), "--low-bits", str(low), "--workers", str(workers), "--compress", codec)
    report(name, all(got.get(n) == expected[n] for n in ns), f"{len(got)} of {len(ns)} lines")

for codec in ("zstd", "none"):
    if not have(codec):
        print(f"SKIP resume checks with {codec} | package not installed", flush=True)
        continue
    n = 27
    opts = ["--top-bits", "8", "--low-bits", "9", "--workers", "2", "--compress", codec]
    base = [sys.executable, solver, str(n), "--scratch", scratch]
    d = os.path.join(scratch, f"catchup_disk_n{n}")
    shutil.rmtree(d, ignore_errors=True)

    def kill_mid_size(p, min_done):
        """Wait until min_done sizes are finished and the next is part-written, then kill the solver."""
        while p.poll() is None:
            done = len(glob.glob(os.path.join(d, "*.done")))
            if done >= min_done:
                ks = sorted({int(os.path.basename(f)[1:3]) for f in glob.glob(os.path.join(d, "*.grp"))})
                if ks and ks[-1] >= done and len(glob.glob(os.path.join(d, f"k{ks[-1]:02d}_*.grp"))) > 20:
                    p.kill(); p.wait()
                    return done
            time.sleep(0.02)
        return None

    quiet = dict(stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    first = kill_mid_size(subprocess.Popen(base + opts, **quiet), 11)
    second = kill_mid_size(subprocess.Popen(base + opts + ["--resume"], **quiet), 14)
    report(f"{codec}: solver was stopped twice mid-size", first is not None and second is not None, f"after sizes {first}, {second}")
    r = subprocess.run(base + ["--top-bits", "7"] + opts[2:] + ["--resume"], capture_output=True, text=True)
    report(f"{codec}: resume with a changed setting is refused", r.returncode != 0 and "refused" in r.stdout + r.stderr)
    keep = d + "_keep"
    shutil.rmtree(keep, ignore_errors=True); shutil.copytree(d, keep)
    victim = max(glob.glob(os.path.join(d, "*.grp")), key=os.path.getsize)
    b = bytearray(open(victim, "rb").read()); b[len(b) // 2] ^= 0x40; open(victim, "wb").write(b)
    r = subprocess.run(base + opts + ["--resume"], capture_output=True, text=True)
    out = r.stdout + r.stderr
    report(f"{codec}: a damaged group file stops the run", r.returncode != 0 and ("checksum" in out or "damaged" in out)
           and not any(l.startswith("n=") for l in r.stdout.splitlines()))
    shutil.rmtree(d); os.rename(keep, d)
    r = subprocess.run(base + opts + ["--resume"], capture_output=True, text=True)
    line = [re.sub(r" seconds.*", "", l) for l in r.stdout.splitlines() if l.startswith("n=")]
    report(f"{codec}: resumed run gives the logged n = 27 line", line == [N27], str(line)[:60])
    report(f"{codec}: scratch files removed at the end", not os.path.exists(d))

print("ALL PASS" if not failed else f"{len(failed)} FAILED: {failed}")
sys.exit(1 if failed else 0)
