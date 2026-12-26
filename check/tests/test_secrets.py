"""Spec 055, slice 03: no secret goes in. Every value is put together here, so that no scanner takes this file for a leak."""

import hashlib
import json
import subprocess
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
