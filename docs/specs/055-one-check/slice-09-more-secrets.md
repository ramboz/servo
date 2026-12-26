---
status: done
---

# 055-09: Secrets in JSON, in code and in addresses

[055-03](slice-03-secrets.md) says in its notes what it doesn't find. This closes three of those.

## Acceptance Criteria

1. A value behind a secret name is found by the same rule as today also where the name is in quotes, as in JSON, YAML or a dict (`"api_key": "…",`), and after `const`, `let`, `var`, `final` or `static`,
   with or without a type (`const apiKey: string = "…";`). A trailing comma or semicolon doesn't hide it.
2. A password in an address, `scheme://user:password@host`, is found, wherever it stands in a line. Not found are: a placeholder or a variable (`$PASS`, `${PASS}`, `{password}`, `<password>`, `%s`), a host that is this
   computer (`localhost`, `127.0.0.1`, `[::1]`) or an example (`example.com`, `.test`, `.invalid`, `.local`), and a password that is the same as the user or the word `password`.
3. A Twilio API key, `SK` and 32 hexadecimal digits, is found as a token in a known format, and not inside a longer word or number.
4. All else about a hit is as in 055-03: the value is never shown, nothing of the project runs, and an entry in main's `.jig/secret-allow` lets it pass. Entries made before go on counting.
5. Code that only talks about secrets passes, such as `"token": self.read_token()`, `const password = getPassword();`, `"secretName": "database-credentials"` and a regular expression for one of these.
6. Run over every file that git tracks in this repo and in the checkouts of jig, hopper and gauge, the new rules find nothing that isn't written as a secret, such as a test's. The notes say what was found and why it is right.
7. No line, however long or odd, makes the scan slow: 1 MB in one line takes less than 2 seconds.

## Notes

- A password in an address has the rule name "password in an address", and an entry has the digest of `scheme://user:password@host`. A
  password that is a token in a known format is found as that token, as before.
- The new forms of a name are looked for only in a line with no other hit, so a line that was one hit before is still that hit, with the same digest.
- Also passed over in an address: what counts as a placeholder behind a name (`xxxx`, `your-…`, `example`, `changeme`, …, and anything that
  starts with `$` or `<`), `%d`-like formats, `...`, and a password that starts like a pattern, with `[` or `(`. A real password of one of these
  forms gets through. So does one with an unencoded `/`, `?`, `#`, quote or space, or with more than 200 characters.
- The hosts that are passed over are those of criterion 2 only. `example.org` and `example.net` are not among them.
- As before, a line starts with its name, or nothing is found: `{"api_key": "…"}` on its own line counts, and a second pair in such a line, or
  `config["api_key"] = "…"`, doesn't. The lead may have `{`, `-` and spaces. `public`, `private`, `protected`, `readonly`, `pub` and `export` may
  stand beside the words of criterion 1. A Go `apiKey := "…"` is not found.
- A Twilio key directly after `_` or another letter or digit is not found, also in text such as `\nSK…`.
- A JSON Web Token is now found from its second part back. The regex from its start took over 3 seconds for 1 MB of `eyJ`. What is found is the same.
- Criterion 6, 2026-12-26, over every tracked file of servo (1,111), jig (2,401), hopper (307) and gauge (437): the new rules add one hit, jig's
  `v3/tests/test_cross_repo.py:149`, a test's address with a user and a password written out. That is what the rule is for. The old rules lose none.
- Criterion 7 is tested on the scan of the line itself. The slowest line tried took 0.7 seconds on a Mac, under Python 3.9.
