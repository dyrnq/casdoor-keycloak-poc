package com.example.oidcpoc;

import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.LinkedHashMap;
import java.util.Map;

public record OidcProvider(
        String name,
        boolean enabled,
        String clientId,
        String clientSecret,
        String authorizationUri,
        String tokenUri,
        String userinfoUri,
        String redirectUri,
        String scope) {

    public static OidcProvider disabled(String name) {
        return new OidcProvider(name, false, "", "", "", "", "", "", "");
    }

    public String authorizationUrl(String state, String nonce) {
        Map<String, String> query = new LinkedHashMap<>();
        query.put("response_type", "code");
        query.put("client_id", clientId);
        query.put("redirect_uri", redirectUri);
        query.put("scope", scope);
        query.put("state", state);
        query.put("nonce", nonce);
        return authorizationUri + "?" + formEncode(query);
    }

    public static String formEncode(Map<String, String> params) {
        StringBuilder builder = new StringBuilder();
        for (Map.Entry<String, String> entry : params.entrySet()) {
            if (builder.length() > 0) {
                builder.append('&');
            }
            builder.append(urlEncode(entry.getKey())).append('=').append(urlEncode(entry.getValue()));
        }
        return builder.toString();
    }

    private static String urlEncode(String value) {
        return URLEncoder.encode(value == null ? "" : value, StandardCharsets.UTF_8);
    }
}
