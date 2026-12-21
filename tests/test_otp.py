import importlib.util
import json
import os
import stat
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

# Real exports + expected output from github.com/scito/extract_otp_secrets
# (example_export.txt / example_output.csv), independent of this decoder.
PI_WITH_ISSUER = "otpauth-migration://offline?data=CjUKEPqlBekzoNEukL7qlsjBCDYSDnBpQHJhc3BiZXJyeXBpGgtyYXNwYmVycnlwaSABKAEwAhABGAEgACjr4JKK%2B%2F%2F%2F%2F%2F8B"
PI_TWO = "otpauth-migration://offline?data=CigKEPqlBekzoNEukL7qlsjBCDYSDnBpQHJhc3BiZXJyeXBpIAEoATACCjUKEPqlBekzoNEukL7qlsjBCDYSDnBpQHJhc3BiZXJyeXBpGgtyYXNwYmVycnlwaSABKAEwAhABGAEgACiQ7OOa%2Bf%2F%2F%2F%2F8B"
HOTP_DEMO = "otpauth-migration://offline?data=CiUKEPqlBekzoNEukL7qlsjBCDYSCWhvdHAgZGVtbyABKAEwATgEEAEYASAAKNuv15j6%2F%2F%2F%2F%2FwE%3D"
ENCODING = "otpauth-migration://offline?data=CjYKEPqlBekzoNEukL7qlsjBCDYSHGVuY29kaW5nOiDCv8Okw4TDqcOJPyAoZGVtbykgASgBMAIQARgBIAAorfCurv%2F%2F%2F%2F%2F%2FAQ%3D%3D"
PI_SECRET = "7KSQL2JTUDIS5EF65KLMRQIIGY"

# Hand-encoded (python, not this decoder): GitHub TOTP/SHA1/6 + issuer-less
# HOTP/SHA256/8 counter 300; batch index 0 of size 2.
BATCH_1_OF_2 = "otpauth-migration://offline?data=CjQKCkhlbGxvId6tvu8SGEdpdEh1YjphbGljZUBleGFtcGxlLmNvbRoGR2l0SHViIAEoATACCjYKFDEyMzQ1Njc4OTAxMjM0NTY3ODkwEhPFvWx1xaVvdcSNa8O9IGvFr8WIGgAgAigCMAE4rAIQARgCIAAo%2B%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2FAQ%3D%3D"
# Same export (batch id -5), index 1 of 2: Second/carol.
BATCH_2_OF_2 = "otpauth-migration://offline?data=CiEKA3h5ehIMU2Vjb25kOmNhcm9sGgZTZWNvbmQgASgBMAIQARgCIAEo%2B%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2FAQ%3D%3D"
# "Acme:bob" with empty issuer field, then an entry with no name/issuer at all.
NAMELESS = "otpauth-migration://offline?data=ChYKAmFiEghBY21lOmJvYhoAIAAoADACCg4KAmFiEgAaACAAKAAwAg%3D%3D"


@pytest.fixture(scope="session")
def otp():
    loader = SourceFileLoader("otp_under_test", str(ROOT / "otp"))
    spec = importlib.util.spec_from_loader("otp_under_test", loader)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["otp_under_test"] = mod
    loader.exec_module(mod)
    return mod


FAKE_PASS = r'''#!/usr/bin/env python3
import json, os, sys
store = os.environ["PASSWORD_STORE_DIR"]
data = sys.stdin.read()
with open(os.environ["FAKE_PASS_LOG"], "a") as f:
    f.write(json.dumps({"argv": sys.argv[1:], "stdin": data}) + "\n")
args = sys.argv[1:]
if args[:2] == ["init", "-p"]:
    folder = os.path.join(store, args[2])
    os.makedirs(folder, exist_ok=True)
    open(os.path.join(folder, ".gpg-id"), "w").write(args[3] + "\n")
elif args[:2] == ["otp", "insert"]:
    name = args[-1]
    if name in os.environ.get("FAKE_PASS_FAIL", "").split(","):
        print("Cannot parse OTP key URI: " + data.strip(), file=sys.stderr)
        sys.exit(1)
    path = os.path.join(store, name + ".gpg")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w").write(data)
elif args[:1] == ["otp"]:
    out = os.environ.get("FAKE_PASS_CODE", "123456")
    if out.startswith("ERR:"):
        print(out[4:], file=sys.stderr)
        sys.exit(1)
    print(out)
'''


class Store(type(Path())):
    def calls(self):
        log = Path(os.environ["FAKE_PASS_LOG"])
        return [json.loads(l) for l in log.read_text().splitlines()] if log.exists() else []


@pytest.fixture
def store(tmp_path, monkeypatch, otp):
    store = Store(tmp_path / "store")
    store.mkdir()
    (store / ".gpg-id").write_text("KEYID\n")
    bindir = tmp_path / "bin"
    bindir.mkdir()
    fake = bindir / "pass"
    fake.write_text(FAKE_PASS.replace("/usr/bin/env python3", sys.executable, 1))
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    log = tmp_path / "pass.log"
    monkeypatch.setenv("PATH", f"{bindir}:/usr/bin:/bin")
    monkeypatch.setenv("PASSWORD_STORE_DIR", str(store))
    monkeypatch.setenv("FAKE_PASS_LOG", str(log))
    monkeypatch.delenv("OTP_PASS_PREFIX", raising=False)
    return store


# --- decode -----------------------------------------------------------------

def test_decode_real_export(otp):
    batch = otp.decode_migration(PI_WITH_ISSUER)
    assert batch.index == 0 and batch.size == 1
    (e,) = batch.entries
    assert (e.type, e.issuer, e.account, e.secret) == ("totp", "raspberrypi", "pi@raspberrypi", PI_SECRET)
    assert (e.algorithm, e.digits) == ("SHA1", 6)


def test_decode_real_export_two_entries(otp):
    entries = otp.decode_migration(PI_TWO).entries
    assert [(e.issuer, e.account) for e in entries] == [("", "pi@raspberrypi"), ("raspberrypi", "pi@raspberrypi")]


def test_decode_real_hotp(otp):
    (e,) = otp.decode_migration(HOTP_DEMO).entries
    assert (e.type, e.account, e.counter, e.secret) == ("hotp", "hotp demo", 4, PI_SECRET)


def test_decode_real_non_ascii_name_splits_issuer(otp):
    (e,) = otp.decode_migration(ENCODING).entries
    # GA stores "Issuer:account" in the name when the issuer field is empty
    assert (e.issuer, e.account) == ("encoding", "¿äÄéÉ? (demo)")


def test_decode_enums_batches_and_varints(otp):
    batch = otp.decode_migration(BATCH_1_OF_2)
    assert (batch.index, batch.size) == (0, 2)
    gh, h = batch.entries
    assert (gh.issuer, gh.account, gh.secret, gh.algorithm, gh.digits) == (
        "GitHub", "alice@example.com", "JBSWY3DPEHPK3PXP", "SHA1", 6)
    assert (h.type, h.issuer, h.account, h.algorithm, h.digits, h.counter) == (
        "hotp", "", "Žluťoučký kůň", "SHA256", 8, 300)
    assert h.secret == "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"


def test_decode_defaults_and_nameless(otp):
    a, b = otp.decode_migration(NAMELESS).entries
    assert (a.issuer, a.account, a.secret, a.algorithm, a.digits) == ("Acme", "bob", "MFRA", "SHA1", 6)
    assert (b.issuer, b.account) == ("", "")


@pytest.mark.parametrize("text", ["otpauth://totp/x?secret=AA", "hello", ""])
def test_decode_not_applicable(otp, text):
    assert otp.decode_migration(text) is None


# --- uri / naming -------------------------------------------------------------

def test_key_uri(otp):
    gh = otp.decode_migration(BATCH_1_OF_2).entries[0]
    assert gh.uri() == ("otpauth://totp/GitHub:alice%40example.com?secret=JBSWY3DPEHPK3PXP"
                        "&issuer=GitHub&algorithm=SHA1&digits=6&period=30")
    h = otp.decode_migration(BATCH_1_OF_2).entries[1]
    assert h.uri().startswith("otpauth://hotp/%C5%BDlu")
    assert h.uri().endswith("&algorithm=SHA256&digits=8&counter=300")


def test_key_uri_nameless_gets_label(otp):
    # pass-otp rejects a key URI without an account name
    b = otp.decode_migration(NAMELESS).entries[1]
    assert b.uri().startswith("otpauth://totp/unnamed?secret=MFRA")


def test_pass_name(otp):
    gh, h = otp.decode_migration(BATCH_1_OF_2).entries
    assert otp.pass_name(gh, "otp") == "otp/GitHub/alice@example.com"
    assert otp.pass_name(h, "otp") == "otp/Žluťoučký_kůň"
    assert otp.pass_name(otp.decode_migration(NAMELESS).entries[1], "otp") == "otp/unnamed"
    e = otp.Entry(type="totp", issuer=" a/b ", account="c  d", secret="AA")
    assert otp.pass_name(e, "x") == "x/a_b/c_d"


def test_redact(otp):
    assert otp.redact("bad: otpauth://totp/x?secret=AA end") == "bad: <redacted> end"
    assert "data=" not in otp.redact("otpauth-migration://offline?data=XYZ")


# --- import -------------------------------------------------------------------

def run(otp, capsys, *argv, stdin=None, monkeypatch=None):
    if stdin is not None:
        import io
        monkeypatch.setattr(sys, "stdin", io.StringIO(stdin))
    rc = otp.main(list(argv))
    out, err = capsys.readouterr()
    return rc, out, err


def test_import_stdin_inserts_via_stdin_and_skips(otp, store, capsys, monkeypatch):
    rc, out, err = run(otp, capsys, "import", "-", stdin=BATCH_1_OF_2 + "\n" + PI_TWO + "\n",
                       monkeypatch=monkeypatch)
    assert rc == 0
    inserts = [c for c in store.calls() if c["argv"][:2] == ["otp", "insert"]]
    assert [c["argv"][2] for c in inserts] == [
        "otp/GitHub/alice@example.com", "otp/pi@raspberrypi", "otp/raspberrypi/pi@raspberrypi"]
    # the key URI goes over stdin, never argv
    assert inserts[0]["stdin"].startswith("otpauth://totp/GitHub:alice%40example.com?secret=JBSWY3DPEHPK3PXP")
    assert not any("secret=" in a for c in inserts for a in c["argv"])
    assert "skipped otp/Žluťoučký_kůň (hotp)" in out
    assert "imported 3, skipped 1" in out
    assert "secret" not in out + err
    # BATCH_1_OF_2 says 2 batches, only index 0 seen
    assert "1 of 2 export QR codes missing" in err


def test_import_skips_existing(otp, store, capsys, monkeypatch):
    (store / "otp/raspberrypi").mkdir(parents=True)
    (store / "otp/raspberrypi/pi@raspberrypi.gpg").write_text("old")
    rc, out, _ = run(otp, capsys, "import", "-", stdin=PI_WITH_ISSUER, monkeypatch=monkeypatch)
    assert rc == 0
    assert store.calls() == []
    assert (store / "otp/raspberrypi/pi@raspberrypi.gpg").read_text() == "old"
    assert "skipped otp/raspberrypi/pi@raspberrypi (exists)" in out


def test_import_name_collisions(otp, store, capsys, monkeypatch):
    run(otp, capsys, "import", "-", stdin=PI_WITH_ISSUER + "\n" + PI_WITH_ISSUER,
                     monkeypatch=monkeypatch)
    names = [c["argv"][2] for c in store.calls()]
    assert names == ["otp/raspberrypi/pi@raspberrypi", "otp/raspberrypi/pi@raspberrypi-2"]


def test_import_continues_past_failed_insert(otp, store, capsys, monkeypatch):
    monkeypatch.setenv("FAKE_PASS_FAIL", "otp/pi@raspberrypi")
    rc, out, err = run(otp, capsys, "import", "-", stdin=PI_TWO, monkeypatch=monkeypatch)
    assert rc == 1
    assert "imported otp/raspberrypi/pi@raspberrypi" in out
    assert "skipped otp/pi@raspberrypi (pass exit 1)" in out
    assert "secret=" not in out + err


def test_import_prefix_env(otp, store, capsys, monkeypatch):
    monkeypatch.setenv("OTP_PASS_PREFIX", "2fa")
    run(otp, capsys, "import", "-", stdin=PI_WITH_ISSUER, monkeypatch=monkeypatch)
    assert store.calls()[0]["argv"][2] == "2fa/raspberrypi/pi@raspberrypi"


def test_import_dry_run(otp, store, capsys, monkeypatch):
    rc, out, _ = run(otp, capsys, "import", "-n", "-", stdin=PI_WITH_ISSUER, monkeypatch=monkeypatch)
    assert rc == 0 and store.calls() == []
    assert "would import otp/raspberrypi/pi@raspberrypi" in out


def test_import_requires_initialised_store(otp, store, capsys, monkeypatch):
    (store / ".gpg-id").unlink()
    rc, _, err = run(otp, capsys, "import", "-", stdin=PI_WITH_ISSUER, monkeypatch=monkeypatch)
    assert rc == 2 and "pass init" in err


def test_import_no_migration_uri(otp, store, capsys, monkeypatch):
    rc, _, err = run(otp, capsys, "import", "-", stdin="otpauth://totp/x?secret=AA\n",
                     monkeypatch=monkeypatch)
    assert rc == 2 and "no otpauth-migration" in err
    assert "secret=" not in err


def test_import_images_uses_qr_reader(otp, store, capsys, monkeypatch):
    monkeypatch.setattr(otp, "qr_texts_from_image", lambda p: ["otpauth://totp/x?secret=A", PI_WITH_ISSUER])
    rc, out, _ = run(otp, capsys, "import", "a.png")
    assert rc == 0 and "imported 1" in out


def test_import_without_args_uses_camera(otp, store, capsys, monkeypatch):
    monkeypatch.setattr(otp, "scan_camera", lambda device: [PI_WITH_ISSUER])
    rc, out, _ = run(otp, capsys, "import")
    assert rc == 0 and "imported 1" in out


def test_camera_collector_stops_when_all_batches_seen(otp):
    c = otp.BatchCollector()
    assert not c.add("junk")
    assert not c.add(BATCH_1_OF_2)          # 1 of 2
    assert not c.add(BATCH_1_OF_2)          # duplicate frame
    assert c.status() == "1/2 QR codes"
    assert not c.add(PI_WITH_ISSUER)        # another, complete export: first one still half-seen
    assert c.add(BATCH_2_OF_2)
    assert c.uris() == [BATCH_1_OF_2, PI_WITH_ISSUER, BATCH_2_OF_2]


def test_import_full_batch_no_warning(otp, store, capsys, monkeypatch):
    _, out, err = run(otp, capsys, "import", "-", stdin=BATCH_1_OF_2 + "\n" + BATCH_2_OF_2,
                       monkeypatch=monkeypatch)
    assert "imported otp/Second/carol" in out
    assert "missing" not in err


# --- list / code --------------------------------------------------------------

def test_list(otp, store, capsys):
    for f in ["otp/GitHub/alice@example.com.gpg", "otp/solo.gpg", "web/site.gpg"]:
        (store / f).parent.mkdir(parents=True, exist_ok=True)
        (store / f).write_text("")
    rc, out, _ = run(otp, capsys, "list")
    assert rc == 0 and out.splitlines() == ["otp/GitHub/alice@example.com", "otp/solo"]


def test_code(otp, store, capsys, monkeypatch):
    monkeypatch.setenv("FAKE_PASS_CODE", "654321")
    rc, out, _ = run(otp, capsys, "code", "otp/a")
    assert rc == 0 and out == "654321\n"
    assert store.calls()[0]["argv"] == ["otp", "otp/a"]


def test_code_failure_redacted(otp, store, capsys, monkeypatch):
    monkeypatch.setenv("FAKE_PASS_CODE", "ERR:Cannot parse OTP key URI: otpauth://totp/x?secret=AA")
    rc, out, err = run(otp, capsys, "code", "otp/a")
    assert rc == 1 and out == "" and "secret=" not in err


def test_code_rejects_non_numeric(otp, store, capsys, monkeypatch):
    monkeypatch.setenv("FAKE_PASS_CODE", "gpg: WARNING: something")
    rc, out, _ = run(otp, capsys, "code", "otp/a")
    assert rc == 1 and out == ""


def test_import_refuses_uri_as_argument(otp, store, capsys):
    # an argv URI lands in shell history and ps; point at stdin, don't echo it
    rc, _, err = run(otp, capsys, "import", PI_WITH_ISSUER)
    assert rc == 2 and "otp import -" in err
    assert "data=" not in err
    assert store.calls() == []


# --- setup: interactive key creation --------------------------------------------

FAKE_GPG = r'''#!/usr/bin/env python3
import json, os, sys
data = sys.stdin.read()
with open(os.environ["FAKE_GPG_LOG"], "a") as f:
    f.write(json.dumps({"argv": sys.argv[1:], "stdin": data}) + "\n")
if os.environ.get("FAKE_GPG_FAIL"):
    print("gpg: key generation failed: boom", file=sys.stderr)
    sys.exit(2)
print("[GNUPG:] KEY_CREATED B 492E0046C23F7B3C7A9D9634D40F25908D560504")
'''
FPR = "492E0046C23F7B3C7A9D9634D40F25908D560504"


@pytest.fixture
def setup_env(otp, store, tmp_path, monkeypatch):
    gpg = tmp_path / "bin" / "gpg"
    gpg.write_text(FAKE_GPG.replace("/usr/bin/env python3", sys.executable, 1))
    gpg.chmod(gpg.stat().st_mode | stat.S_IEXEC)
    log = tmp_path / "gpg.log"
    monkeypatch.setenv("FAKE_GPG_LOG", str(log))
    monkeypatch.setattr(otp, "interactive", lambda: True)

    def answers(replies=(), passphrases=()):
        r, pp = iter(replies), iter(passphrases)
        monkeypatch.setattr("builtins.input", lambda prompt="": next(r))
        monkeypatch.setattr(otp.getpass, "getpass", lambda prompt="": next(pp))

    def gpg_calls():
        return [json.loads(l) for l in log.read_text().splitlines()] if log.exists() else []

    return answers, gpg_calls


def keygen_args(call):
    argv = call["argv"]
    return argv[argv.index("--quick-gen-key") + 1:]


def test_setup_prompts_and_creates_key_with_passphrase(otp, setup_env, store, capsys):
    answers, gpg_calls = setup_env
    answers(["Jane Doe", "jane@example.org", "2y", "y"], ["hunter2 horse", "hunter2 horse"])
    rc, out, err = run(otp, capsys, "setup")
    assert rc == 0, err
    (gen,) = gpg_calls()
    assert keygen_args(gen) == ["Jane Doe <jane@example.org>", "default", "default", "2y"]
    assert gen["stdin"] == "hunter2 horse"                     # over stdin only
    assert not any("hunter2" in a for a in gen["argv"])
    assert "hunter2" not in out + err
    assert [c["argv"] for c in store.calls()] == [["init", "-p", "otp", FPR]]
    assert "expires: 2y" in out


def test_setup_custom_prefix_and_import_without_root_key(otp, setup_env, store, capsys, monkeypatch):
    (store / ".gpg-id").unlink()
    monkeypatch.setenv("OTP_PASS_PREFIX", "private/2fa")
    folder = store / "private/2fa"
    folder.mkdir(parents=True)
    answers, _ = setup_env
    answers(["", "", "", ""], ["pw", "pw"])
    rc, _, err = run(otp, capsys, "setup")
    assert rc == 0, err
    assert store.calls()[0]["argv"] == ["init", "-p", "private/2fa", FPR]
    rc, _, err = run(otp, capsys, "import", "-", stdin=PI_WITH_ISSUER, monkeypatch=monkeypatch)
    assert rc == 0, err
    assert store.calls()[1]["argv"] == ["otp", "insert", "private/2fa/raspberrypi/pi@raspberrypi"]


@pytest.mark.parametrize("existing", [".gpg-id", "account.gpg"])
def test_setup_refuses_existing_key_or_entries_before_keygen(otp, setup_env, store, capsys, existing):
    _, gpg_calls = setup_env
    (store / "otp").mkdir()
    (store / "otp" / existing).write_text("existing")
    rc, _, err = run(otp, capsys, "setup")
    assert rc == 2 and "not an empty directory" in err
    assert gpg_calls() == [] and store.calls() == []


@pytest.mark.parametrize("prefix", ["", ".", "..", "/otp", "link/otp"])
def test_setup_requires_store_subfolder(otp, setup_env, store, capsys, monkeypatch, prefix):
    _, gpg_calls = setup_env
    (store / "link").symlink_to(store)
    monkeypatch.setenv("OTP_PASS_PREFIX", prefix)
    rc, _, err = run(otp, capsys, "setup")
    assert rc == 2 and err
    assert gpg_calls() == [] and store.calls() == []


def test_setup_defaults_and_reprompts(otp, setup_env, capsys):
    answers, gpg_calls = setup_env
    answers(["", "not-an-email", "", "soon", "", ""], ["", "a", "b", "pw", "pw"])
    rc, out, err = run(otp, capsys, "setup")
    assert rc == 0, err
    uid, _, _, expire = keygen_args(gpg_calls()[0])
    assert uid.startswith("otp <") and expire == "never"
    assert "not an email" in out and "expiry must be" in out
    assert "empty passphrase" in out and "don't match" in out
    assert gpg_calls()[0]["stdin"] == "pw"


def test_setup_can_be_declined(otp, setup_env, store, capsys):
    answers, gpg_calls = setup_env
    answers(["", "", "", "n"])
    rc, _, _ = run(otp, capsys, "setup")
    assert rc == 1 and gpg_calls() == [] and store.calls() == []


def test_setup_flags_skip_prompts(otp, setup_env, capsys):
    answers, gpg_calls = setup_env
    answers(["y"], ["pw", "pw"])
    rc, _, err = run(otp, capsys, "setup", "--uid", "X <x@y.z>", "--expire", "1y")
    assert rc == 0, err
    assert keygen_args(gpg_calls()[0]) == ["X <x@y.z>", "default", "default", "1y"]


def test_setup_needs_a_terminal(otp, setup_env, capsys, monkeypatch):
    monkeypatch.setattr(otp, "interactive", lambda: False)
    rc, _, err = run(otp, capsys, "setup")
    assert rc == 2 and "terminal" in err


def test_setup_keygen_failure_skips_pass_init(otp, setup_env, store, capsys, monkeypatch):
    answers, _ = setup_env
    answers(["", "", "", ""], ["pw", "pw"])
    monkeypatch.setenv("FAKE_GPG_FAIL", "1")
    rc, _, err = run(otp, capsys, "setup")
    assert rc == 2 and "boom" in err and store.calls() == []
