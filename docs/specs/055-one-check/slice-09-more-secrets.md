---
status: done
---

# 055-09: Secrets in JSON, in code and in addresses

[055-03](slice-03-secrets.md) says in its notes what it doesn't find. This closes three of those.

## Acceptance Criteria

1. A value behind a secret name is found by the same rule as today also where the name is in quotes, as in JSON, YAML or a dict (`"api_key": "…",`), and after `const`, `let`, `var`, `final` or `static`,
   with or without a type (`const apiKey: string = "…";`). A trailing comma or semicolon doesn't hide it.
2. A password in an address, `scheme://user:password@host`, is found, wherever it stands in a line. Not found are: a placeholder or a variable (`$PASS`, `${PASS}`, `{password}`, `<password>`, `%s`), a host that is this
   computer (`localhost`, `127.0.0.1`, `[::1]`) or an example (`example.com`, `.test`, `.invalid`, `.local`), and a password that is the same as the user or is one of the words `password`, `pass`, `passwd`, `pwd`,
   `secret` and `token`, in any letter case. A host without a dot, such as `host` or `db`, and `example.org` and `example.net` are not found either.
3. A Twilio API key, `SK` and 32 hexadecimal digits, is found as a token in a known format, and not inside a longer word or number.
4. All else about a hit is as in 055-03: the value is never shown, nothing of the project runs, and an entry in main's `.jig/secret-allow` lets it pass. Entries made before go on counting.
5. Code that only talks about secrets passes, such as `"token": self.read_token()`, `const password = getPassword();`, `"secretName": "database-credentials"` and a regular expression for one of these.
6. Run over every file that git tracks in this repo and in the checkouts of jig, hopper and gauge, the new rules find nothing that isn't written as a secret, such as a test's. The notes say what was found and why it is right.
7. No line, however long or odd, makes the scan slow: 1 MB in one line takes less than 2 seconds.

## Notes

- A password in an address has the rule name "password in an address", and an entry has the digest of `scheme://user:password@host`. A
  password that is a token in a known format is found as that token, as before.
- The new forms of a name are looked for only in a line with no other hit, so a line that was one hit before is still that hit, with the same digest.
- The words, the hosts without a dot, `example.org` and `example.net` in criterion 2 were decided by the coordinator after the fresh review,
  as a false alarm blocks somebody's pull request. **So a real password for a one-word host, such as a service in a compose file, isn't found.**
- A password in an address is made of what RFC 3986 allows there (letters, digits, `-._~!$&'()*+,;=:@` and `%` with two hexadecimal digits),
  and `^` and `|`, with a letter or a digit among them. So a regex or a format, which needs `[`, `\`, `{` or a `%` of its own, is none. A real
  password with one of those, unencoded, gets through. So does one with `/`, `?`, `#`, a quote or a space, or with more than 200 characters.
- No password either: what counts as a placeholder behind a name (`xxxx`, `your-…`, `example`, …, and all that starts with `$` or `<`),
  `__NAME__` and `&lt;…`. The user part is judged the same way: if it is a placeholder or a variable, or holds a token in a known format, the
  address isn't reported. The token is, as one hit, so an entry for it suffices.
- A name and a value that are both in quotes count wherever they stand, also in a long line, also as `config["api_key"] = "…"`. A value in
  quotes ends at its closing quote. The digest of an entry is of the whole line, as before. In a line that already has a hit, a second value
  behind a name isn't looked for, so that the entry for that hit goes on counting.
- Without quotes around the name, the line starts with it, after `{`, `-`, spaces and the words of criterion 1, or also `public`, `private`,
  `protected`, `readonly`, `pub` and `export`.
- Not found: a value in backticks or in C#'s `@"…"`; an unquoted value with `as const` or a `/* comment */` behind it; a quoted name with a
  space or a slash; `"…" => "…"`; a value that ends in `=`; `{ apiKey: "…" }` after a declaration; `apiKey := "…"`; and an address written
  `postgres:\/\/` in escaped JSON.
- At most 50 secrets are named one by one, then one line says how many more there are. All values are hidden, in one pass over each text.
- A Twilio key directly after `_` or another letter or digit is not found, also in text such as `\nSK…`.
- A JSON Web Token is now found from its second part back. The regex from its start took over 3 seconds for 1 MB of `eyJ`. What is found is the same, but for a
  token glued to the end of a JSON Web Token without anything between them: then only the web token is named.
- **After the second review**, whose cases are tests now: a value without quotes counts after `const` and the like, or before a `,` or `;`, only if it starts
  like a known token. In code it is the name of something, such as `createHmacSHA256Signer`. And if git has to escape a file name with a secret in
  it, the parts of the name are hidden too, as other lines spell it differently. Not found is a pair in double quotes in a file name.
- An address with a password that is shorter than 16 characters in all is reported, but not hidden where else it is shown.
- Criterion 6, 2026-12-26, after the review's fixes, over every tracked file of servo (1,111), jig (2,401), hopper (310) and gauge (437): the
  new rules add one hit, jig's `v3/tests/test_cross_repo.py:149`, a test's address with a user and a password written out. That is what the rule
  is for. The old rules lose none.
- Also over installed third-party packages (`node_modules` of four projects and the standard library of Python 3.9). None has a real secret, so
  every hit is a false alarm: 16 with this slice as first built, 10 now. All 10 are in two projects. Five are example passwords written into an
  address, four are AWS's example `"clientSecret": "VERYLONGSECRET…"` in a comment, and one is its `"SecretId": "MyTestDatabaseSecret1"`,
  which is a name. The last five are new with the pairs that count anywhere in a line.
- Criterion 7 holds for the whole `servo check --static`: about 1 second for 1 MB in one line with 28,000 to 47,000 different secrets, at most
  1.5 seconds. 1 MB of short lines of the shapes that were slow takes under 1 second to scan.
