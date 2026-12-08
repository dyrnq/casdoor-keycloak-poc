package com.example.oidcpoc;

import java.util.LinkedHashMap;
import java.util.Map;

import org.noear.solon.annotation.Controller;
import org.noear.solon.annotation.Inject;
import org.noear.solon.annotation.Mapping;
import org.noear.solon.core.handle.Context;
import org.noear.snack4.ONode;

@Controller
public class HomeController {

    @Inject
    private OidcProviders providers;

    @Mapping("/")
    public void home(Context ctx) {
        Object userObject = ctx.session("user");
        if (userObject instanceof Map<?, ?> user) {
            ctx.outputAsHtml(renderAuthenticated(user));
        } else {
            ctx.outputAsHtml(renderLoginPage());
        }
    }

    @Mapping("/me")
    public void me(Context ctx) {
        Object userObject = ctx.session("user");
        if (userObject instanceof Map<?, ?> user) {
            Map<String, Object> result = new LinkedHashMap<>();
            result.put("authenticated", true);
            result.putAll((Map<String, String>) user);
            ctx.outputAsJson(ONode.serialize(result));
        } else {
            ctx.status(401);
            ctx.outputAsJson("{\"authenticated\":false}");
        }
    }

    @Mapping("/health")
    public void health(Context ctx) {
        ctx.outputAsJson("{\"status\":\"UP\"}");
    }

    private String renderLoginPage() {
        StringBuilder html = new StringBuilder();
        html.append("<!doctype html><html><head><meta charset=\"utf-8\">")
                .append("<title>Casdoor + Keycloak POC</title></head><body>")
                .append("<h1>OIDC POC (Solon)</h1>")
                .append("<p>Choose an identity provider to sign in:</p><ul>");
        for (OidcProvider provider : providers.enabled()) {
            html.append("<li><a href=\"/login/oauth2/authorization/")
                    .append(provider.name())
                    .append("\">Sign in with ")
                    .append(provider.name())
                    .append("</a></li>");
        }
        html.append("</ul></body></html>");
        return html.toString();
    }

    private String renderAuthenticated(Map<?, ?> user) {
        StringBuilder html = new StringBuilder();
        html.append("<!doctype html><html><head><meta charset=\"utf-8\">")
                .append("<title>Signed in - Casdoor + Keycloak POC</title></head><body>")
                .append("<h1>Signed in</h1><ul>")
                .append("<li>Provider: ").append(escape(user.get("provider"))).append("</li>")
                .append("<li>Subject: ").append(escape(user.get("subject"))).append("</li>")
                .append("<li>Name: ").append(escape(user.get("name"))).append("</li>")
                .append("<li>Email: ").append(escape(user.get("email"))).append("</li>")
                .append("</ul>")
                .append("<p><a href=\"/me\">View /me JSON</a></p>")
                .append("<p><a href=\"/logout\">Log out</a></p>")
                .append("</body></html>");
        return html.toString();
    }

    private static String escape(Object value) {
        if (value == null) {
            return "";
        }
        String text = String.valueOf(value);
        return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                .replace("\"", "&quot;").replace("'", "&#39;");
    }
}
