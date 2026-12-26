---
status: ready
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
