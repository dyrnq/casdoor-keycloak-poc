package com.example.oidcpoc;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.Base64;
import java.util.LinkedHashMap;
import java.util.Map;

import org.noear.snack4.ONode;

public class OidcClient {

    private final HttpClient http = HttpClient.newBuilder()
            .connectTimeout(Duration.ofSeconds(10))
            .followRedirects(HttpClient.Redirect.NORMAL)
            .build();

    public OidcUser exchange(OidcProvider provider, String code, String expectedNonce) {
        try {
            String tokenBody = requestToken(provider, code);
            ONode token = ONode.ofJson(tokenBody);

            String tokenError = token.get("error").getString("");
            if (!tokenError.isEmpty()) {
                throw new OidcException("token endpoint error: " + tokenError);
            }

            String accessToken = token.get("access_token").getString("");
            if (accessToken.isEmpty()) {
                throw new OidcException("token response missing access_token: " + tokenBody);
            }

            String idToken = token.get("id_token").getString("");
            if (!idToken.isEmpty() && expectedNonce != null && !expectedNonce.isEmpty()) {
                verifyNonce(idToken, expectedNonce);
            }

            return fetchUserinfo(provider, accessToken);
        } catch (OidcException e) {
            throw e;
        } catch (Exception e) {
            throw new OidcException("OIDC exchange failed: " + e.getMessage(), e);
        }
    }

    private String requestToken(OidcProvider provider, String code) throws Exception {
        Map<String, String> form = new LinkedHashMap<>();
        form.put("grant_type", "authorization_code");
        form.put("code", code);
        form.put("redirect_uri", provider.redirectUri());
        form.put("client_id", provider.clientId());
        form.put("client_secret", provider.clientSecret());

        HttpRequest request = HttpRequest.newBuilder(URI.create(provider.tokenUri()))
                .timeout(Duration.ofSeconds(15))
                .header("Content-Type", "application/x-www-form-urlencoded")
                .header("Accept", "application/json")
                .POST(HttpRequest.BodyPublishers.ofString(OidcProvider.formEncode(form)))
                .build();

        HttpResponse<String> response = http.send(request, HttpResponse.BodyHandlers.ofString());
        if (response.statusCode() >= 400) {
            throw new OidcException("token endpoint returned HTTP "
                    + response.statusCode() + ": " + response.body());
        }
        return response.body();
    }

    private OidcUser fetchUserinfo(OidcProvider provider, String accessToken) throws Exception {
        HttpRequest request = HttpRequest.newBuilder(URI.create(provider.userinfoUri()))
                .timeout(Duration.ofSeconds(15))
                .header("Authorization", "Bearer " + accessToken)
                .header("Accept", "application/json")
                .GET()
                .build();

        HttpResponse<String> response = http.send(request, HttpResponse.BodyHandlers.ofString());
        if (response.statusCode() >= 400) {
            throw new OidcException("userinfo endpoint returned HTTP "
                    + response.statusCode() + ": " + response.body());
        }

        ONode user = ONode.ofJson(response.body());
        return new OidcUser(
                provider.name(),
                user.get("sub").getString(""),
                user.get("name").getString(""),
                user.get("email").getString(""),
                firstNonBlank(
                        user.get("preferred_username").getString(""),
                        user.get("preferredUsername").getString(""),
                        user.get("username").getString("")));
    }

    private void verifyNonce(String idToken, String expectedNonce) {
        String[] parts = idToken.split("\\.");
        if (parts.length < 2) {
            return;
        }
        try {
            String payload = new String(Base64.getUrlDecoder().decode(parts[1]), StandardCharsets.UTF_8);
            ONode claims = ONode.ofJson(payload);
            String nonce = claims.get("nonce").getString("");
            if (!expectedNonce.equals(nonce)) {
                throw new OidcException("id_token nonce mismatch");
            }
        } catch (OidcException e) {
            throw e;
        } catch (Exception ignored) {
            // Best-effort nonce check; signature validation is intentionally out of scope for this POC.
        }
    }

    private static String firstNonBlank(String... values) {
        for (String value : values) {
            if (value != null && !value.isBlank()) {
                return value;
            }
        }
        return "";
    }
}
