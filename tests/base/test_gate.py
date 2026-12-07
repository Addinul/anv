"""Landing gate (Claude polish, ILMUCODE-CL-LP): a page of its own shown on
every visit before the app; its files are served and nothing of the app
shell paints until the visitor has chosen."""

from __future__ import annotations


def test_shell_carries_the_gate(client):
    html = client.get("/").text
    assert 'id="gate"' in html
    assert "/css/gate.css" in html
    # the app shell is hidden until this tab has picked demo or sign-in
    assert "anv_entered" in html


def test_gate_files_served(client):
    for path in ("/js/gate.js", "/css/gate.css",
                 "/img/landing/ilmucode-logo-white.png",
                 "/img/landing/horizon-brass.jpg",
                 "/img/landing/horizon-purple.jpg"):
        assert client.get(path).status_code == 200, path


def test_gate_css_hides_app_until_entered(client):
    css = client.get("/css/gate.css").text
    assert "html:not(.entered) #app" in css
    assert "prefers-reduced-motion" in css


def test_gate_has_both_languages(client):
    js = client.get("/js/gate.js").text
    for words in ("Every point, pinned to its source.", "Try the demo",
                  "Setiap hujah, berpaut pada sumbernya.", "Cuba demo",
                  "Powered by", "Dikuasakan oleh"):
        assert words in js


def test_gate_wordmark_is_oratrice(client):
    js = client.get("/js/gate.js").text
    assert "Oratrice" in js
    assert "?bg=" not in js
