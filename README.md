# News Channel Web

Wii News Channel in a web browser (WebAssembly), for phones and computers. It is the original channel's program,
decompiled and ported to run natively, built with Emscripten: WebGL 2 draws, SDL3 takes input and sound.
Unofficial fan project; not affiliated with or endorsed by Nintendo or WiiLink.

Hosted (for testing): https://news.quatricsoftware.com/

## What is here

* `source/news/` the decompiled channel and its native PC backend (CC0, see `LICENSE`)
* `source/web/` the browser part: page shell, launch arguments, site files (SEO, icons, manifest),
  `serve.py` (a local test server) and `deploy/` (Caddy configuration for a real server)

**Nintendo's channel files are not in this repository.** You bring your own copy of the channel
(`News Channel (PAL) (WiiLink).wad`), and the build extracts what it needs from it.

## Build

Needs Emscripten, CMake 3.24+, Ninja, and Python 3 with `libWiiPy`.

Run the Wii build once first; see **Build** in `source/web/README.md`.

```sh
source/web/build.sh --news "News Channel (PAL) (WiiLink).wad" --out build-web
python3 source/web/serve.py build-web 8080        # then open http://localhost:8080/newschannel.html
```

The result in `build-web/` holds Nintendo's data: keep it private. `serve.py` also forwards
`/proxy/news/` to WiiLink's news server, because the browser cannot read that server directly (it sends no CORS
header). A real host needs the same forwarding: `source/web/deploy/Caddyfile.container`.

More in `source/web/README.md` (limits, status, the touch controls, the unfinished portrait mode).

## Credits and licence

* Decompilation and PC backend: [wii-news-channel](https://github.com/hotlandsoftware/wii-news-channel) (CC0 1.0)
* Native PC backend and the Windows ports: the
  [wii-news-forecast-pc](https://github.com/TechAlberto/wii-news-forecast-pc) project (CC0 1.0)
* Live data: WiiLink
* Wii and the channel artwork are Nintendo's and are not covered by the licence above.

---

More open-source projects from [quatric software](https://quatricsoftware.com/).
