# Demo shop

`demo/web/` is the demo shop of
[web-agent-testers](https://github.com/pierridotite/web-agent-testers/tree/c74bfbc/demo-site)
by Pierre Raffalli (MIT), copied unchanged so the web testers have something to find.

Serve it locally:

```bash
python3 -m http.server 4173 --bind 127.0.0.1 --directory demo/web
```

Planted bugs a tester should find on the default page:

1. After "Add to cart", the header still says `Cart (0)`.
2. The newsletter field has a placeholder and no label.

Upstream also switches on more seeded bugs with `?bug=<id>`; their list is in
web-agent-testers' `bench/bugs.json`.
