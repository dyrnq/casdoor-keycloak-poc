package com.example.oidcpoc;

import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.Map;

import org.noear.solon.Solon;
import org.noear.solon.SolonProps;
import org.noear.solon.annotation.Component;

@Component
public class OidcProviders {

    private final String baseUrl;
    private final Map<String, OidcProvider> providers = new LinkedHashMap<>();

    public OidcProviders() {
        SolonProps cfg = Solon.cfg();
        this.baseUrl = stripTrailingSlash(cfg.get("app.base-url", "http://localhost:8080"));
        register(cfg, "casdoor");
        register(cfg, "keycloak");
    }

    private void register(SolonProps cfg, String name) {
        String prefix = "oidc." + name + ".";
        boolean enabled = cfg.getBool(prefix + "enabled", false);
        if (!enabled) {
            providers.put(name, OidcProvider.disabled(name));
            return;
        }

        OidcProvider provider = new OidcProvider(
                name,
                true,
                cfg.get(prefix + "client-id", ""),
                cfg.get(prefix + "client-secret", ""),
                cfg.get(prefix + "authorization-uri", ""),
                cfg.get(prefix + "token-uri", ""),
                cfg.get(prefix + "userinfo-uri", ""),
                baseUrl + "/login/oauth2/code/" + name,
                cfg.get(prefix + "scope", "openid profile email"));
        providers.put(name, provider);
    }

    private static String stripTrailingSlash(String value) {
        if (value != null && value.endsWith("/")) {
            return value.substring(0, value.length() - 1);
        }
        return value;
    }

    public OidcProvider get(String name) {
        return providers.get(name);
    }

    public Collection<OidcProvider> enabled() {
        return providers.values().stream().filter(OidcProvider::enabled).toList();
    }
}
