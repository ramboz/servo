"""Spec 055, slice 03: no secret goes in. Every value is put together here, so that no scanner takes this file for a leak."""

import hashlib
import json
import subprocess
import sys
import time

import pytest
from servo_helper import SERVO, accept, slice_path, slice_text

RANDOM = "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8"  # 36 characters
GITHUB = "gh" + "p_" + RANDOM
AWS = "AK" + "IA" + "Q3EGRTY7UIOP2ASD"
AWS_KEY = "/aB3+" * 8  # 40 characters
HEX = "0123456789abcdef" * 4
HEAD, END = "-----BEGIN " + "RSA PRIVATE KEY-----", "-----END " + "RSA PRIVATE KEY-----"
BODY = "MII" + "EowIBAAKCAQEAu1SU1LfVLPHCozMxH2Mo4lgOEePzNm0tRgeLezV6ffAt0gun"
SEALED_HEAD = "-----BEGIN " + "ENCRYPTED PRIVATE KEY-----"
SEALED = "k9Q2" * 16  # nothing in it says that it is a key
KEY = f"{HEAD}\n{BODY}\n{END}\n"
PEM, NAMED, TOKEN = "PEM private key block", "secret-named assignment", "token in a known format"


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def leaks(project, *values, args=("--static",)):
    """The check failed for a secret, and shows none of the values. Gives the result."""
    r = project.check(*args)
    assert r.code == 1 and r.has("FAILED", "secret"), r.text
    assert not any(v in r.text for v in (GITHUB, BODY, AWS, RANDOM, *values)), "a value is shown"
    return r


@pytest.mark.parametrize("line, rule", [
    ('{"Authorization": "Bearer ' + GITHUB + '"}', TOKEN),
    (f"curl 'https://x.test/?q=%22{GITHUB}%22'", TOKEN),
    ("x" * 3000 + " " + GITHUB, TOKEN),
    ("a = f('github" + "_pat_" + RANDOM * 2 + "')", TOKEN),
    ("- gl" + "pat-" + RANDOM[:20], TOKEN),
    ("xo" + "xb-123456789012-" + RANDOM, TOKEN),
    ("url: AI" + "za" + RANDOM[:35], TOKEN),
    ("(sk" + "-ant-api03-" + RANDOM + ")", TOKEN),
    ("sk" + "_live_" + RANDOM, TOKEN),
    ("h" + "f_" + RANDOM, TOKEN),
    ("//registry/:_authToken=np" + "m_" + RANDOM, TOKEN),
    ("jwt ey" + "J" + RANDOM + ".ey" + "J" + RANDOM + "." + RANDOM, TOKEN),
    *((f"use gh{kind}_{RANDOM} now", TOKEN) for kind in "ousr"),
    ("use shp" + "at_" + HEX[:32], TOKEN), ("use do" + "p_v1_" + HEX, TOKEN), ("use ya" + "29." + RANDOM, TOKEN),
    ("client = OpenAI(api_key='sk" + "-or-v1-" + HEX + "')", TOKEN), ("API_KEY=sk" + "-or-v1-" + HEX + " # mine", NAMED),
    ("use sk" + "-" + HEX[:32] + " now", TOKEN),
    ("password = py" + "pi-AgEIcHlwaS5vcmc" + RANDOM * 4, TOKEN), ("use GOC" + "SPX-" + RANDOM[:28], TOKEN),
    ("SLACK_APP_TOKEN=xa" + "pp-1-A0123ABCDEF-1234567890123-" + HEX, NAMED), ("use whs" + "ec_" + RANDOM[:32], TOKEN),
    ("use S" + "G." + RANDOM[:22] + "." + (RANDOM * 2)[:43], TOKEN),
    ("curl https://hooks.sl" + "ack.com/services/T0123ABCD/B0123ABCD/" + RANDOM[:24], TOKEN),
    (f"AWS_SECRET_ACCESS_KEY={AWS_KEY}", NAMED), (f"aws_secret_access_key = '{AWS_KEY}'  # prod", NAMED),
    (f"DB_PASSWORD={RANDOM} # prod", NAMED), ("API_KEY=sk" + "-" + RANDOM[:18].lower(), NAMED),
    (f"id {AWS} here", "AWS access key id"),
    ("DB_PASSWORD=" + RANDOM, NAMED),
    ("export my_token: '" + RANDOM + "'", NAMED),
    ("use dck" + "r_pat_" + RANDOM[:27], TOKEN), ("use hv" + "s." + RANDOM[:24], TOKEN), ("use li" + "n_api_" + (RANDOM * 2)[:40], TOKEN),
    ("use sb" + "p_" + HEX[:40], TOKEN), ("AGE-SEC" + "RET-KEY-1" + "QPZRY9X8GF2TVDW0S3JN54KHCE6MUA7L" * 2, TOKEN),
    *((SEALED_HEAD + sep + SEALED, PEM) for sep in ("\\n", "\\r\\n", " ", '\\n" + "', "\\\\n")),
    (SEALED_HEAD.replace("ENCRYPTED", "RSA") + "\\nProc-Type: 4,ENC" + "RYPTED\\nDEK-Info: AES-128-CBC,0A\\n\\n" + SEALED, PEM),
    (f"KEY='{SEALED_HEAD}", PEM), (f'"{SEALED_HEAD}\\n" +\n  "{SEALED}\\n"', PEM), (f"'{SEALED_HEAD}',\n\n\n'{SEALED}',", PEM),
    ("MII" + "FHTBOBgkqhkiG9w0BBQ0wQTApBgkqhkiG", PEM), ("MIH" + "sMFcGCSqGSIb3DQEFDTBKMCkGCSqGSIb3", PEM),
    (KEY.replace("\n", "\\n"), PEM), (HEAD, PEM), (HEAD.replace("RSA", "ENCRYPTED"), PEM), (f'  "{BODY}",', PEM),
])
def test_ac01_known_formats_wherever_they_stand(project, line, rule):
    project.work({"docs/notes.md": f"one\ntwo\n{line}\n"})
    head = project.git("rev-parse", "HEAD")
    r = leaks(project, line)
    assert r.has("FAILED", head[:12], "docs/notes.md:3", rule)


def test_ac01_a_later_commit_that_removes_it_does_not_help(project):
    project.work({"app.py": f"x = '{GITHUB}'\n"})
    bad = project.git("rev-parse", "--short=12", "HEAD")
    project.commit({"app.py": "x = 1\n"})
    assert leaks(project).has("FAILED", bad, "app.py:1")


def test_ac01_what_a_merge_adds_counts_and_what_it_brings_from_main_does_not(project):
    project.work({"docs/a.md": "a\n"})
    project.main({"docs/leak.md": f"{GITHUB}\n"})  # it is on main already, no pull request can keep it out
    project.git("switch", "-q", "work")
    project.git("merge", "-q", "--no-edit", "main")
    assert project.check("--static").code == 3
    project.git("switch", "-q", "-C", "evil", "main~1")
    project.commit({"docs/a.md": "a\n"})
    project.git("merge", "-q", "--no-commit", "--no-ff", "main")
    project.commit({"docs/b.md": f"one\n{AWS}\n"}, "merge")
    assert len(project.git("rev-list", "--parents", "-1", "HEAD").split()) == 3
    r = leaks(project)
    assert r.has("docs/b.md:2") and "leak.md" not in r.text


def test_ac01_the_merge_that_github_makes_repeats_nothing(project):
    project.work({"docs/a.md": f"{GITHUB}\n"})
    project.git("switch", "-q", "--detach", "main")
    project.git("merge", "-q", "--no-ff", "--no-edit", "work")
    assert leaks(project, args=("--branch", "work")).out.count("FAILED") == 1


@pytest.mark.parametrize("content", [
    b"\x00\x01\xff" + GITHUB.encode() + b"\x00", f"key\n{GITHUB}\n".encode("utf-16"), f"a\r\n{KEY}".encode()])
def test_ac01_binary_looking_files_count(project, content):
    project.work({"data.bin": content, ".gitattributes": "*.bin binary -diff\n"})
    leaks(project)


def test_ac01_renamed_files_and_odd_names_count(project):
    filler = "".join(f"line {i}\n" for i in range(30))
    project.main({"docs/old.md": filler + GITHUB + "\n"})
    project.git("switch", "-q", "-C", "work", "main")
    (project.repo / "docs/old.md").rename(project.repo / "docs/new é name.md")
    project.commit({})
    assert leaks(project).has("docs/new é name.md:31")
    project.work({"docs/a\nb.md": f"++ b/docs/other.md\n@@ -1 +1 @@\ncommit x\n{GITHUB}\n"})
    r = leaks(project)
    assert r.has("a\\nb.md", ":4")


def test_ac01_a_commit_message_counts(project):
    project.work({"docs/a.md": "a\n"})
    project.commit({"docs/b.md": "b\n"}, f"docs: use it\n\nwith {GITHUB}")
    assert leaks(project).has("commit message:3", TOKEN)


def test_ac01_a_first_commit_without_parents_counts(project):
    project.git("switch", "-q", "--orphan", "island")
    project.commit({"docs/island.md": f"{GITHUB}\n"})
    project.git("switch", "-q", "-C", "work", "main")
    project.git("merge", "-q", "--no-edit", "--allow-unrelated-histories", "island")
    assert leaks(project).has("docs/island.md:1")


def test_ac02_the_message_says_what_to_do(project):
    project.work({"docs/a.md": f"{GITHUB}\n"})
    r = leaks(project)
    assert r.has("Revoke it")
    data = project.data("--static")
    assert data["verdict"] == "fail" and any("docs/a.md:1" in x and TOKEN in x for x in data["reasons"])
    assert GITHUB not in str(data)
    assert leaks(project, args=("--json",))


def test_ac02_after_a_hit_nothing_of_the_project_runs(project):
    """A check that fails, such as a linter, prints the line that it doesn't like."""
    project.settings(checks={"lint": "cat src.txt; false"}, setup="cat src.txt; touch ../ran")
    project.work({"src.txt": f"{GITHUB}\n"})
    for args in (), ("--json",):
        r = leaks(project, args=args)
        assert r.has("not checked here", "secret", "print") and "lint" not in r.text


def test_ac02_a_token_in_a_file_name_is_found_and_not_shown(project):
    project.work({f"docs/{GITHUB}.md": "x\n"})
    assert leaks(project).has("FAILED", "file name", TOKEN)
    project.commit({f"docs/{GITHUB}.md": f"{HEAD}\n"})  # git lists this commit first
    assert leaks(project).has("FAILED", PEM)
    project.main({f"docs/{GITHUB}.md": "x\n"})
    project.work({f"docs/{GITHUB}.md": None})
    assert project.check("--static").code == 3, "taking it out is no new leak"


def test_ac02_other_messages_do_not_show_it_either(project):
    project.work({"servo.json": json.dumps({**project.config, GITHUB: 1, "checks": {GITHUB: "true"}}, indent=1)})
    leaks(project)
    leaks(project, args=("--static", "--json"))
    project.work({slice_path("001-01"): slice_text(GITHUB, accept("001-01"))})
    leaks(project)


def test_ac02_short_lines_beside_a_key_stay_readable(project):
    project.work({"docs/a.md": f"{HEAD}\na\n1\n{BODY}\n{END}\n"})
    assert leaks(project).has("FAILED", "docs/a.md:1", PEM, "Revoke it")


def test_ac01_a_diff_tool_of_the_owner_hides_nothing(project):
    project.git("config", "diff.external", "true")
    project.git("config", "diff.x.command", "true")
    project.git("config", "diff.x.textconv", "true")
    project.work({"docs/a.md": f"{GITHUB}\n", ".gitattributes": "*.md diff=x\n"})
    leaks(project)


@pytest.mark.parametrize("line", [
    "OPENAI_API_KEY=sk-your-key-here", "token: <token>", "API_KEY=$API_KEY", "password: xxxx", "api_key = 'changeme'",
    "GITHUB_TOKEN=gh" + "p_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx", "AK" + "IAIOSFODNN7EXAMPLE",
    "secret = os.environ['A']", "token = None", "max_token_count = 100000000000000000000000", "class='sk-folding-cube-with-long-name-1'",
    "-----BEGIN " + "CERTIFICATE-----",
    "MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAu1SU1LfVLPHCozMxH2Mo",
    # talk about keys, and code that handles them
    f'if "{HEAD}" in text:',
    f"if line.startswith('{HEAD}'):\n    return parse_the_private_key(line)", f'HEADER = "{HEAD}"\nFOOTER = "{END}"',
    f"It starts with `{HEAD}`.\nInternationalization follows.", f'BEGIN = "{HEAD}\\n"\nprivateKeyContentEnd = 1',
    f'"{HEAD}",\nloadPrivateKeyFrom(path)', f"grep -l '{HEAD}' *.pem", f"<key>{HEAD}</key>", f'"key": "{HEAD}\\n...\\n{END}\\n"',
    "self.hvs.some_method_of_the_thing_here()", "sbp_oauth_configuration_of_the_project",
    # what a program calls its things
    "tokenizer: PreTrainedTokenizerBase", "input_tokens_details: UsageInputTokensDetails", "token: CancellationTokenSource",
    "token_loader_cls = FileWebIdentityTokenLoader", "tokenizer = hf_tokenizer", "token_class = RefreshTokenSerializer",
    "token_class = OAuth2AccessTokenSerializer", "token_fn = parseAPITokenFromURL",
    "PASSWORD_HASHER = PBKDF2PasswordHasher", "secretName: productionTlsCertificate2024",
    "tokens = hf_model.tokenize(text[0])", "token = hf_hub_download(repo, 'model-00001')", "primary_token = pk_token",
    # paths and addresses, two of them with 40 characters
    "token_path = src/auth/tokens/RefreshTokenV2/handler/", "token_path = src/auth/OAuth2Token/Provider2Tests/main",
    "token_file = /var/run/secrets/kubernetes.io/serviceaccount/token2",
    "token_url: https://login.example.org/OAuth2/v2/Token", "token_url = api/v2/OAuth2/Token/refresh/7",
    # what a README shows
    "export OPENAI_API_KEY=sk-...", "ANTHROPIC_API_KEY=sk-ant-...", "ANTHROPIC_API_KEY=sk-ant-api03-...", "GITHUB_TOKEN=gh" + "p_...",
    "SLACK_TOKEN=xoxb-...", "NPM_TOKEN=npm_...", "JWT_SECRET=eyJ...", "GITHUB_TOKEN=gh" + "p_your_personal_access_token",
    "GITHUB_TOKEN=gh" + "p_YOUR_PERSONAL_ACCESS_TOKEN_GOES_HERE", "API_KEY=yourApiKeyGoesHere123456", "xoxb-your-token-1234567890",
    "commit 9fc34ed687176960c2ee92f5f16eac2dd68242bd", "sec" + "ret: 0x9fc34ed687176960c2ee92f5f1",
])
def test_ac03_placeholders_pass(project, line):
    project.work({"docs/a.md": f"{line}\n"})
    r = project.check("--static")
    assert r.code == 3, r.text


def test_the_table_has_paths_as_long_as_an_aws_key():
    assert len("src/auth/OAuth2Token/Provider2Tests/main") == len(AWS_KEY) == 40


def test_ac03_an_example_file_may_name_made_up_values_but_no_token(project):
    project.work({".env.example": f"DB_PASSWORD={RANDOM}\n"})
    assert project.check("--static").code == 3
    project.work({".env.example": f"DB_PASSWORD={GITHUB}\n"})
    leaks(project)


@pytest.mark.parametrize("content, rule, snippet", [
    (f"a = '{GITHUB}'\n", TOKEN, GITHUB), (f"DB_PASSWORD={RANDOM}\n", NAMED, f"DB_PASSWORD={RANDOM}"),
    (f"MY_TOKEN={GITHUB}\n", NAMED, f"MY_TOKEN={GITHUB}"), (KEY, PEM, KEY.strip()), (KEY.replace("\n", "\r\n"), PEM, KEY.strip()),
])
def test_ac04_exceptions_are_mains(project, content, rule, snippet):
    entry = f"docs/k.txt | {rule} | {digest(snippet)} | made up for a test\n"
    project.work({"docs/k.txt": content, ".jig/secret-allow": entry})
    r = leaks(project)
    assert r.has("docs/k.txt", rule, digest(snippet)), "the owner is told what to add"
    project.main({".jig/secret-allow": f"# reviewed\n{entry}"})
    project.work({"docs/k.txt": content})
    assert project.check("--static").code == 3
    project.work({"docs/k.txt": content.replace("0", "9")})
    leaks(project)
    project.work({"docs/other.txt": content})
    leaks(project)
    project.main({".jig/secret-allow": entry.replace("made up for a test", "")})
    project.work({"docs/k.txt": content})
    leaks(project)


def test_ac04_the_list_is_an_owner_file(project):
    project.work({"app.py": "x = 1\n", ".jig/secret-allow": "# x\n"})
    r = project.check("--static")
    assert r.code == 1 and r.has("owner files")


def test_ac05_docs_only_and_without_a_config_too(project):
    project.work({"docs/a.md": f"{GITHUB}\n"})
    leaks(project, args=())
    project.main({"servo.json": "{"})
    project.work({"docs/a.md": f"{GITHUB}\n"})
    leaks(project)


def test_ac06_the_set_up_page_names_push_protection():
    assert "push protection" in (SERVO.parent / "README.md").read_text().lower()


def test_a_history_that_is_cut_off_is_not_known(project):
    """The branch merges a side branch whose first commits were not fetched, so nobody could look at them."""
    project.work({"docs/a.md": f"{GITHUB}\n"}, branch="side")
    for text in "bcd":
        project.commit({"docs/a.md": f"{text}\n"})
    project.main({"docs/more.md": "x\n"})
    project.git("switch", "-q", "-C", "work", "main")
    project.git("merge", "-q", "--no-edit", "side")
    project.git("push", "-q", "origin", "main", "work")
    for depth, known in (3, False), (20, True):
        copy = project.root / f"copy{depth}"
        subprocess.run(["git", "clone", "-q", f"--depth={depth}", "--no-single-branch", project.remote.as_uri(), str(copy)],
                       check=True, env=project.env)
        r = project.check("--static", "--head", "origin/work", cwd=copy)
        assert r.has("FAILED", "secret") if known else r.code == 2 and r.has("NOT KNOWN", "secret", "history"), r.text


def test_long_lines_made_to_be_slow_are_not(project):
    lines = [*["token = a" + " " * 1900 + "b c"] * 2000, *["token" * 390] * 2000, *["token = a #" + " #" * 900 + "b"] * 500,
             f'"{HEAD}" ' * 50_000, "-----BEGIN " + "PRIVATE KEY-----" + "+/ " * 100_000 + ".",
             "ey" + "J" * 1 + ("ey" + "J") * 100_000, "sk" + "-" + "sk-" * 100_000, "api_key" * 50_000, "-----BEGIN " + "A " * 100_000]
    project.work({"docs/a.md": "\n".join(lines) + "\n"})
    start = time.time()
    assert project.check("--static").code == 3
    assert time.time() - start < 20


def test_ac02_neither_do_the_annotations_and_the_summary_on_github(project):
    value = "gh" + "p_" + "a1B2" * 9
    project.work({"app.py": f"KEY = '{value}'\n"})
    summary = project.root / "summary.md"
    r = project.check(env={"GITHUB_ACTIONS": "true", "GITHUB_STEP_SUMMARY": str(summary)})
    assert r.code == 1 and r.has("::error", "secret") and value not in r.text + summary.read_text()


def test_ac02_hiding_a_value_makes_no_command_for_the_runner(project):
    """`##` before a hidden value would read `##[hidden]`, which the runner takes for a command."""
    value = "gh" + "p_" + "a1B2" * 9
    project.work({"app.py": f"KEY = '{value}'\n", f"##{value}": "x\n"})
    r = project.check(env={"GITHUB_ACTIONS": "true"})
    assert r.code == 1 and r.has("## [hidden]") and "##[" not in r.text, r.text


# Spec 055, slice 09. Addresses and keys are put together here too.

PASS_WORD = "s3cr3t" + "Value9"
TWILIO = "S" + "K" + HEX[:32]
ADDRESS = "password in an address"


def address(password=PASS_WORD, host="db.internal", user="app", scheme="postgres"):
    return f"{scheme}://{user}:{password}@{host}/x"


@pytest.mark.parametrize("line", [
    f'"api_key": "{RANDOM}",', f'"api_key":"{RANDOM}"', f"'password': '{RANDOM}',", f'{{"client_secret": "{RANDOM}"}}',
    f'- "token": {RANDOM}', f'api_key: "{RANDOM}",', f'password = "{RANDOM}";', f'const apiKey = "{RANDOM}";',
    f'const apiKey: string = "{RANDOM}";', f"let token = '{RANDOM}'", f'var password = "{RANDOM}";',
    f'final String API_KEY = "{RANDOM}";', f'private static final String API_KEY = "{RANDOM}";', f'static API_KEY: &str = "{RANDOM}";',
    f'const apiKey string = "{RANDOM}"', f'export const API_KEY: string | undefined = "{RANDOM}"; // prod',
    f'"secret": "{AWS_KEY}",  # prod', f'    "db.password": "{RANDOM}"}},',
])
def test_055_09_ac1_quoted_names_and_declarations(project, line):
    project.work({"docs/a.md": f"one\n{line}\n"})
    assert leaks(project, line).has("FAILED", "docs/a.md:2", NAMED)


@pytest.mark.parametrize("line", [
    address(), address(scheme="redis", user=""), address(scheme="git+ssh", host="git.acme.io:22"), f'url = "{address()}",',
    f"see ({address()}) here", "x" * 3000 + " " + address(), address(host="[2001:db8::1]"), address(host="10.0.0.7:5432"),
    address(password="p%40" + "ssw0rd"), address(password="pa@" + "ssw0rd"), address(host="localhost.acme.io"),
    address(host="example.community"), address(user="app@tenant"), address(password="pa$" + "word1"),
])
def test_055_09_ac2_a_password_in_an_address(project, line):
    project.work({"docs/a.md": f"one\n{line}\n"})
    assert leaks(project, PASS_WORD, line).has("FAILED", "docs/a.md:2", ADDRESS)


@pytest.mark.parametrize("line", [
    *(address(password=p) for p in ("$PASS", "${PASS}", "{password}", "<password>", "%s", "%(password)s", "{0}", "xxxx", "****", "...")),
    *(address(host=h) for h in ("localhost", "localhost:5432", "127.0.0.1:80", "[::1]:6379", "example.com", "db.example.com:5432",
                                "api.test", "a.b.invalid", "printer.local", "LocalHost.")),
    address(password="app"), address(password="password"), address(password="PASSWORD"), address(user="%s", password="%s"),
    "https://github.com:443/a@b", "ssh://git@github.com:22/x", "see https://acme.io/a:b@c", "mailto:someone@acme.io",
])
def test_055_09_ac2_what_is_no_password(project, line):
    project.work({"docs/a.md": f"{line}\n"})
    r = project.check("--static")
    assert r.code == 3, r.text


def test_055_09_ac2_an_example_file_may_not_hold_one_either(project):
    project.work({".env.example": f"DATABASE_URL={address()}\n"})
    assert leaks(project, PASS_WORD).has("FAILED", ADDRESS)


@pytest.mark.parametrize("line", [TWILIO, f"sid = '{TWILIO}'", f'{{"sid":"{TWILIO}"}}', "key=" + TWILIO[:2] + TWILIO[2:].upper() + "."])
def test_055_09_ac3_a_twilio_key(project, line):
    project.work({"docs/a.md": f"one\n{line}\n"})
    assert leaks(project, TWILIO, line).has("FAILED", "docs/a.md:2", TOKEN)


@pytest.mark.parametrize("line", ["TA" + TWILIO, "9" + TWILIO, TWILIO + "a", TWILIO + "7", TWILIO + "z", TWILIO[:-1], "id_" + TWILIO])
def test_055_09_ac3_not_inside_a_longer_word_or_number(project, line):
    project.work({"docs/a.md": f"{line}\n"})
    r = project.check("--static")
    assert r.code == 3, r.text


@pytest.mark.parametrize("line, rule, snippet", [
    (f'"api_key": "{RANDOM}",', NAMED, f'"api_key": "{RANDOM}",'),
    (f"see {address()} here", ADDRESS, address().removesuffix("/x")),
    (TWILIO, TOKEN, TWILIO),
])
def test_055_09_ac4_an_exception_lets_it_pass(project, line, rule, snippet):
    project.main({".jig/secret-allow": f"docs/k.txt | {rule} | {digest(snippet)} | made up for a test\n"})
    project.work({"docs/k.txt": f"{line}\n"})
    r = project.check("--static")
    assert r.code == 3, r.text


@pytest.mark.parametrize("line, snippet", [  # each was one hit before this slice, with this digest
    (f'"token": "{GITHUB}",', GITHUB), (f'const apiKey = "{GITHUB}";', GITHUB), (f"API_KEY={GITHUB};", GITHUB),
    (f"git clone https://x-access-token:{GITHUB}@github.com/a/b", GITHUB),
])
def test_055_09_ac4_entries_made_before_go_on_counting(project, line, snippet):
    project.main({".jig/secret-allow": f"docs/k.txt | {TOKEN} | {digest(snippet)} | made up for a test\n"})
    project.work({"docs/k.txt": f"{line}\n"})
    r = project.check("--static")
    assert r.code == 3, r.text


def test_055_09_ac4_after_a_hit_nothing_of_the_project_runs(project):
    project.settings(checks={"lint": "cat src.txt; false"})
    project.work({"src.txt": f"{address()}\n"})
    r = leaks(project, PASS_WORD, args=())
    assert r.has("not checked here", "secret")


@pytest.mark.parametrize("line", [
    '"token": self.read_token()', '"token": self.read_token(),', "const password = getPassword();", "let token = await readToken();",
    '"secretName": "database-credentials"', '"secretName": "database-credentials",', 'const tokenizer: PreTrainedTokenizerBase = load();',
    'final PasswordEncoder passwordEncoder = new BCryptPasswordEncoder();', '"tokenType": "OAuth2AccessTokenSerializer",',
    r'ADDRESS = r"[a-z]+://[^:/]+:[^@/]+@[\w.-]+"', r'const url = /postgres:\/\/(\w+):(\w+)@(\w+)/;',
    r'DSN = re.compile(r"mysql://[\w.]+:[\w.!]+@db\.internal")', r'PATTERN = "redis://(.*):(.+)@(.*)"',
    "const TWILIO_TOKEN = /SK[0-9a-f]{32}/;", '"password": "[A-Za-z0-9]{20,}",', 'url = f"postgres://{user}:{quote(password)}@{host}"',
    'url = `https://${user}:${encodeURIComponent(token)}@${host}`', '"postgres://%s:%s@%s/%s"',
])
def test_055_09_ac5_code_that_talks_about_secrets_passes(project, line):
    project.work({"docs/a.md": f"{line}\n"})
    r = project.check("--static")
    assert r.code == 3, r.text


@pytest.mark.parametrize("piece", [
    "a", "sk-", "eyJ", "eyJa.", "-----BEGIN ", "-----BEGIN A ", "a://", "a://a:", "a://a:a@", "a:", "@", "a://a:[", "SK", "whsec_", "x ",
    "const ", '"a": ', "{", "\\",
])
def test_055_09_ac7_a_long_line_does_not_make_the_scan_slow(piece):
    sys.path.insert(0, str(SERVO.parent))
    from servo_check.leaks import _hits

    for line in (piece * (1_000_000 // len(piece)), "password = " + piece * (1_000_000 // len(piece)) + ".eyJ"):
        start = time.time()
        list(_hits("a.txt", {1: line}))
        assert time.time() - start < 2


def test_055_09_ac7_many_lines_made_to_be_slow_are_not():
    sys.path.insert(0, str(SERVO.parent))
    from servo_check.leaks import _hits

    lines = ["const " * 300, "const a" + " " * 1900 + "b", "final " + "A " * 900, "let token: " + "a " * 900, '"token' * 300,
             "const token = a" + " //" * 600, "{ " * 900, "static " * 3 + "x" * 1900 + " y"]
    start = time.time()
    list(_hits("a.txt", dict(enumerate(lines * 250, 1))))
    assert time.time() - start < 2


def test_055_09_a_json_web_token_is_still_found_whole():
    """It is looked for another way now, so that no line makes that slow. The digest of an exception has to stay."""
    sys.path.insert(0, str(SERVO.parent))
    from servo_check.leaks import _hits

    part = "ey" + "J" + RANDOM
    jwt = f"{part}.{part}.{RANDOM}-_x"
    for line in (jwt, f"a={jwt};", f"xx_{jwt} {jwt}", "ey" + "J" * 3000 + " " + jwt, f"%22{jwt}%22"):
        found = [(rule, text) for _, rule, text in _hits("a.txt", {1: line})]
        assert found == [(TOKEN, jwt)] * line.count(jwt), line[:80]


# What the review of 055-09 found.

KEY_ID = "sk_" + "test_" + RANDOM


@pytest.mark.parametrize("token, line", [
    (GITHUB, f"git clone https://{GITHUB}:x-oauth-basic@github.com/acme/x"), (GITHUB, f"url: https://{GITHUB}:x-oauth-basic@github.com"),
    (KEY_ID, f"curl https://{KEY_ID}:x@api.acme.io"),
])
def test_055_09_a_token_as_the_user_is_one_hit(project, token, line):
    project.work({"docs/a.md": f"{line}\n"})
    r = leaks(project, token)
    assert r.out.count("FAILED") == 1 and r.has("FAILED", TOKEN), r.text
    project.main({".jig/secret-allow": f"docs/a.md | {TOKEN} | {digest(token)} | revoked\n"})
    project.work({"docs/a.md": f"{line}\n"})
    assert project.check("--static").code == 3


def url(userinfo, host="db.acme.io", scheme="https"):
    return f"{scheme}://{userinfo}@{host}/x"


NOT_A_PASSWORD = [
    url("${GITHUB_TOKEN}:x-oauth-basic", "github.com"), url("$TOKEN:x-oauth-basic"), url("<token>:x-oauth-basic"),
    url("%s:x-oauth-basic"), url("your-token:x-oauth-basic"),
    r're.sub(r"https://[^:]+:[^@]+@github\.com", "https://github.com", url)', r"sed -E 's|https://[^:]*:[^@]*@github.com/|x|'",
    r're.sub(r"https://[^:@]+:[^@]+@github.com", "", url)', r'r"https://x-access-token:\w+@github.com"',
    'r"https://x-access-token:.*@github.com"', 'r"https://x-access-token:[^@]+@github.com"', r'r"postgres://[^:]+:[^@]+@.+"',
    r're.compile(r"://[^:]+:[^@]+@[^/]+")', r're.compile(r"https://\S+:\S+@github\.com")', "sed 's|https://.*:.*@github.com|x|'",
    r'let url = "https://\(user):\(password)@api.acme.io"', 'String.format("mongodb://%1$s:%2$s@%3$s", u, p, h)',
    *(url(f"app:{p}") for p in ("%PASS%", "%DB_PASS%", "%{password}", "%q", "%w", "%2$s", "__PASSWORD__", "&lt;password&gt;", "{}",
                                "{{password}}", "[password]", "-----", "•••", "…", "REDACTED")),
    *(url(f"app:{word}") for word in ("pass", "PASS", "passwd", "pwd", "Secret", "password")),
    *(url("app:" + PASS_WORD, host) for host in ("host", "db", "HOST:5432", "rabbitmq:5672", "example.org", "api.example.net")),
    "postgres://user:pass@host:5432/db", "mysql://root:root@db/x",
]


def test_055_09_a_pattern_a_format_or_a_stand_in_is_no_password(project):
    project.work({"docs/a.md": "\n".join(NOT_A_PASSWORD) + "\n"})
    r = project.check("--static")
    assert r.code == 3, r.text


@pytest.mark.parametrize("password", ["p%40ss%2Fw0rd", "Tr0ub4dor&3", "P@ssw0rd!", "a1.b2~c3_d4-e5", "x(9)+Y*z,;=1", "h^2|k9:m",
                                      "pässw0rd9",
                                      "(S3cret)Value", "ab.+cd9"])
def test_055_09_a_password_with_percent_encoding_and_punctuation(project, password):
    project.work({"docs/a.md": url("app:" + password, scheme="redis") + "\n"})
    assert leaks(project, password).has("FAILED", "docs/a.md:1", ADDRESS)


@pytest.mark.parametrize("line", [
    f'{{"password": "{RANDOM}", "user": "bob"}}', f'{{"user": "bob", "password": "{RANDOM}"}}', f'[{{"password": "{RANDOM}"}}]',
    f'headers = {{"x-api-key": "{RANDOM}"}}', f'config["api_key"] = "{RANDOM}"', f"f(a, 'token': '{RANDOM}')",
    f'const apiKey = "{RANDOM}", other = 1;', f'const apiKey = "{RANDOM}" as const;', f'const apiKey = "{RANDOM}"; /* prod */',
    f'"password": "{RANDOM}" /* old */,', f'let api_key = "{RANDOM}".to_string();', "x" * 3000 + f' {{"password": "{RANDOM}"}}',
])
def test_055_09_a_value_in_quotes_ends_at_its_quote(project, line):
    project.work({"docs/a.md": f"one\n{line}\n"})
    r = leaks(project, line)
    assert r.has("FAILED", "docs/a.md:2", NAMED) and r.out.count("FAILED") == 1, r.text
    project.main({".jig/secret-allow": f"docs/a.md | {NAMED} | {digest(line)} | made up\n"})
    project.work({"docs/a.md": f"one\n{line}\n"})
    assert project.check("--static").code == 3


def test_055_09_a_pair_with_no_secret_passes(project):
    lines = ['{"token_url": "https://acme.io/oauth2/v1/token", "secretName": "database-credentials"}',
             r'PATTERN = r\'"password": "([^"]+)"\'', '{"password": "your-password-here-1234567890", "n": 1}',
             'f(password == "x", "token": "OAuth2AccessTokenSerializer")', 'const label = "password", other = "' + RANDOM + '";']
    project.work({"docs/a.md": "\n".join(lines) + "\n"})
    assert project.check("--static").code == 3


def many(n):
    return " ".join(url(f"a:pw{i:05}", "d.io", "s") for i in range(n))


@pytest.mark.parametrize("line", [many(60), " ".join("AK" + "IA%016d" % i for i in range(60))])
def test_055_09_at_most_50_are_named_one_by_one(project, line):
    project.work({"docs/a.md": line + "\n"})
    r = project.check("--static")
    assert r.code == 1 and r.out.count("adds a secret") == 50 and r.has("FAILED", "10 more"), r.text[-2000:]
    assert "a:pw0" not in r.text and "IA0000" not in r.text
    assert len(project.data("--static")["reasons"]) < 160


def test_055_09_all_values_are_hidden_also_those_that_overlap():
    sys.path.insert(0, str(SERVO.parent))
    from servo_check.report import Report

    report = Report(False, True)
    head = "s://" + "a" * 16
    report.hidden = [head + "-one-and-more", head + "-one", "-more-and-the-rest-of-it", head + "-two"]
    text = f"<{head}-one> <{head}-two{head}-one-and-more> <{head}-one-and-more-and-the-rest-of-it> {head}"
    assert report.hide(text) == f"<[hidden]> <[hidden]> <[hidden]> {head}"


@pytest.mark.parametrize("line", [
    " ".join(url(f"b:c{i}", "d.io", "a") for i in range(60000))[:1_000_000],
    " ".join("AK" + "IA%016d" % i for i in range(47000)),
    (url("b:c1", "d.io", "a") + " ") * 70000,
], ids=["addresses", "aws", "the same address"])  # a name made of 1 MB doesn't fit in the environment
def test_055_09_ac7_the_whole_check_is_not_slow_with_many_hits(project, line):
    project.work({"docs/a.md": line + "\n"})
    start = time.time()
    r = project.check("--static")
    assert r.code == 1 and time.time() - start < 5, time.time() - start


@pytest.mark.parametrize("line", ["-" * 1999, ("const" + " " * 490) * 4, "- " * 999, "{-" * 999, ("let" + " " * 300) * 6])
def test_055_09_ac7_1_mb_of_short_lines_is_not_slow(line):
    sys.path.insert(0, str(SERVO.parent))
    from servo_check.leaks import _hits

    start = time.time()
    list(_hits("a.txt", dict(enumerate([line] * 500, 1))))
    assert time.time() - start < 2, time.time() - start


# After the second review.
@pytest.mark.parametrize("line", [
    "exports.AuthenticationMD5Password = AuthenticationMD5Password;",
    "exports.M365TenantIdNotFoundInTokenError = M365TenantIdNotFoundInTokenError;",
    "const tokenSigner = createHmacSHA256Signer;", "const tokenSigner = createHmacSHA256Signer",
    "password_hasher=PBKDF2SHA256PasswordHasher,", "accessTokenStrategy: JwtRS256AccessTokenStrategy,",
    "tokenCache: useS3TokenCacheClient,", "const secretStore = createK8sSecretStoreClient;",
    url("x-access-token:TOKEN", "github.com"), url("x-token-auth:token", "bitbucket.org"),
])
def test_055_09_ac5_the_name_of_a_function_is_no_secret(project, line):
    project.work({"docs/a.md": f"{line}\n"})
    r = project.check("--static")
    assert r.code == 3, r.text


@pytest.mark.parametrize("line", [f"- api_key: {RANDOM}", f"{{password: {RANDOM}}}", "const apiKey = " + "sk_" + RANDOM + ";"])
def test_055_09_ac1_a_value_without_quotes(project, line):
    project.work({"docs/a.md": f"one\n{line}\n"})
    assert leaks(project, line).has("FAILED", "docs/a.md:2", NAMED)


@pytest.mark.parametrize("name", [f"x{odd}'token':'{RANDOM}'.py" for odd in ("\t", "\n", "\\", "\r\u00e9")])
@pytest.mark.parametrize("folder", ["", "acceptance/"])
def test_055_09_ac4_an_odd_file_name_does_not_show_it(project, name, folder):
    project.work({folder + name: "x = 1\n"})
    for args in ((), ("--json",)):
        r = project.check("--static", *args, title="chore: x", env={"GITHUB_ACTIONS": "true"})
        assert r.code == 1 and "file name" in r.text and RANDOM[:10] not in r.text, r.text
