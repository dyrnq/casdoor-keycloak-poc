package com.example.oidcpoc;

import java.util.LinkedHashMap;
import java.util.Map;

public record OidcUser(String provider, String subject, String name, String email, String preferredUsername) {

    public Map<String, String> toMap() {
        Map<String, String> map = new LinkedHashMap<>();
        map.put("provider", provider);
        map.put("subject", subject);
        map.put("name", name == null ? "" : name);
        map.put("email", email == null ? "" : email);
        map.put("preferredUsername", preferredUsername == null ? "" : preferredUsername);
        return map;
    }
}
