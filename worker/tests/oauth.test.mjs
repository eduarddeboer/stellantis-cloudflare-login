import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { extractAuthorizationCode, allowedLoginUrl, allowedAuthorizeUrl, loginHostObservation } from "../src/oauth.ts";

test("extracts callback code and decodes query parameters", () => {
  assert.equal(extractAuthorizationCode("mymap://oauth2redirect/nl-NL?code=a%2Bb%3D"), "a+b=");
});
test("rejects other schemes and ambiguous callbacks", () => {
  assert.equal(extractAuthorizationCode("https://evil.test/?code=secret"), null);
  assert.equal(extractAuthorizationCode("mymap://oauth2redirect/nl-NL?code=a&code=b"), null);
  assert.equal(extractAuthorizationCode("mymap://oauth2redirect/nl-NL?error=denied"), null);
});
test("host allowlist matches exactly", () => {
  const hosts = "login.example.com,auth.example.com";
  assert.equal(allowedLoginUrl("https://login.example.com/oauth", hosts), true);
  assert.equal(allowedLoginUrl("https://login.example.com.evil.test", hosts), false);
  assert.equal(allowedLoginUrl("http://login.example.com", hosts), false);
  assert.equal(allowedLoginUrl("https://user:pass@login.example.com", hosts), false);
});

test("rejects empty, oversized and duplicate authorization codes", () => {
  assert.equal(extractAuthorizationCode("mymap://oauth2redirect/nl-NL?code="), null);
  assert.equal(extractAuthorizationCode("mymap://oauth2redirect/nl-NL?code=" + "a".repeat(4097)), null);
  assert.equal(extractAuthorizationCode("mymap://oauth2redirect/nl-NL?code=first&code=second"), null);
});

test("rejects login URL bypass attempts", () => {
  const hosts = "login.example.com";
  assert.equal(allowedLoginUrl("https://LOGIN.EXAMPLE.COM/path", hosts), true);
  assert.equal(allowedLoginUrl("https://login.example.com@evil.example", hosts), false);
  assert.equal(allowedLoginUrl("https://login.example.com:8443/path", hosts), false);
  assert.equal(allowedLoginUrl("https://sub.login.example.com/path", hosts), false);
  assert.equal(allowedLoginUrl("https://login.example.com./path", hosts), false);
  assert.equal(allowedLoginUrl("https://login.example.com/path", ""), false);
});

test("accepts official PSA callback schemes and rejects arbitrary callbacks", () => {
  for (const scheme of ["mymap", "mymacsdk", "mymdssdk", "mymopsdk", "mymvxsdk"]) {
    assert.equal(extractAuthorizationCode(`${scheme}://oauth2redirect/nl-NL?code=auth%2Bcode`), "auth+code");
  }
  assert.equal(extractAuthorizationCode("mym://callback?code=old"), null);
  assert.equal(extractAuthorizationCode("mymap://other-host/nl-NL?code=stolen"), null);
  assert.equal(extractAuthorizationCode("mymap://oauth2redirect/nl-NL?error=access_denied"), null);
});


const validAuthorize = new URL("https://idpcvs.peugeot.com/am/oauth2/authorize");
validAuthorize.searchParams.set("client_id", "test-client-not-a-real-account");
validAuthorize.searchParams.set("response_type", "code");
validAuthorize.searchParams.set("redirect_uri", "mymap://oauth2redirect/nl-NL");
validAuthorize.searchParams.set("scope", "openid profile email");
validAuthorize.searchParams.set("locale", "nl-NL");

test("accepts a correctly scoped PSA authorize URL across supported callback schemes", () => {
  for (const scheme of ["mymap", "mymacsdk", "mymdssdk", "mymopsdk", "mymvxsdk"]) {
    const url = new URL(validAuthorize);
    url.searchParams.set("redirect_uri", `${scheme}://oauth2redirect/nl-NL`);
    assert.equal(allowedAuthorizeUrl(url.href, "idpcvs.peugeot.com"), true);
  }
});

test("credential-bearing authorize URL rejects arbitrary paths and third-party redirects", () => {
  const hosts = "idpcvs.peugeot.com";
  const wrongPath = new URL(validAuthorize);
  wrongPath.pathname = "/unrelated/login";
  assert.equal(allowedAuthorizeUrl(wrongPath.href, hosts), false);
  const lookalike = new URL(validAuthorize);
  lookalike.hostname = "idpcvs.peugeot.com.evil.test";
  assert.equal(allowedAuthorizeUrl(lookalike.href, hosts), false);
  for (const redirect of ["https://evil.test/login", "mymap://evil.test/nl-NL", "invalid://oauth2redirect/nl-NL"]) {
    const url = new URL(validAuthorize);
    url.searchParams.set("redirect_uri", redirect);
    assert.equal(allowedAuthorizeUrl(url.href, hosts), false);
  }
});

test("authorize URL rejects missing required fields, unexpected params and duplicate keys", () => {
  const hosts = "idpcvs.peugeot.com";
  for (const key of ["client_id", "redirect_uri", "response_type"]) {
    const url = new URL(validAuthorize);
    url.searchParams.delete(key);
    assert.equal(allowedAuthorizeUrl(url.href, hosts), false);
  }
  const duplicate = new URL(validAuthorize);
  duplicate.searchParams.append("redirect_uri", "mymap://oauth2redirect/other");
  assert.equal(allowedAuthorizeUrl(duplicate.href, hosts), false);
  const extra = new URL(validAuthorize);
  extra.searchParams.append("next", "https://evil.test");
  assert.equal(allowedAuthorizeUrl(extra.href, hosts), false);
  assert.equal(allowedAuthorizeUrl(validAuthorize.href, ""), false);
});

test("host diagnostics identify known categories without relaxing policy or exposing arbitrary URLs", () => {
  const allowed = "idpcvs.peugeot.com";
  assert.deepEqual(loginHostObservation("https://idpcvs.peugeot.com/path?code=secret", allowed), {category:"peugeot_entry",allowed:true});
  assert.deepEqual(loginHostObservation("https://id-dcr.peugeot.com/login", allowed), {category:"peugeot_identity",allowed:false});
  assert.deepEqual(loginHostObservation("https://id-dcr.peugeot.com/login", allowed+",id-dcr.peugeot.com"), {category:"peugeot_identity",allowed:true});
  assert.deepEqual(loginHostObservation("http://idpcvs.peugeot.com/login", allowed), {category:"peugeot_entry",allowed:false});
  assert.deepEqual(loginHostObservation("https://idpcvs.peugeot.com.evil.test/?secret=x", allowed), {category:"other",allowed:false});
});

test("staging permits only the observed Peugeot entry and identity hosts over HTTPS", () => {
  const config = readFileSync(new URL("../wrangler.toml", import.meta.url), "utf8");
  const staging = config.split("[env.staging.vars]")[1].split("\n[")[0];
  const hosts = staging.match(/^ALLOWED_LOGIN_HOSTS = "([^"]+)"$/m)?.[1];
  assert.equal(hosts, "idpcvs.peugeot.com,id-dcr.peugeot.com");
  assert.equal(allowedAuthorizeUrl(validAuthorize.href, hosts), true);
  assert.equal(allowedLoginUrl("https://id-dcr.peugeot.com/login", hosts), true);
  for (const url of ["http://id-dcr.peugeot.com/login", "https://id-dcr.peugeot.com.evil.test/", "https://id-dcr.peugeot.com:8443/", "https://id-dcr.peugeot.com@evil.test/", "https://my.peugeot.com/", "https://sub.id-dcr.peugeot.com/"]) {
    assert.equal(allowedLoginUrl(url, hosts), false);
  }
});


test("callback must match the original app and exact culture path", () => {
  const expected = "mymap://oauth2redirect/nl-NL";
  assert.equal(extractAuthorizationCode(expected + "?code=synthetic", expected), "synthetic");
  for (const bad of ["mymacsdk://oauth2redirect/nl-NL?code=x", "mymap://oauth2redirect/fr-FR?code=x", "mymap://oauth2redirect/nl-NL/other?code=x", "mymap://oauth2redirect/nl-NL?code=x&error=denied", "mymap://oauth2redirect/nl-NL?code=x#fragment"]) {
    assert.equal(extractAuthorizationCode(bad, expected), null);
  }
});
