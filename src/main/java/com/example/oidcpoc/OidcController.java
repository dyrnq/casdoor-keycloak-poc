package com.example.oidcpoc;

import java.security.SecureRandom;
import java.util.Base64;

import org.noear.solon.annotation.Controller;
import org.noear.solon.annotation.Inject;
import org.noear.solon.annotation.Mapping;
import org.noear.solon.annotation.Path;
import org.noear.solon.core.handle.Context;

@Controller
public class OidcController {

    private static final SecureRandom RANDOM = new SecureRandom();

    @Inject
    private OidcProviders providers;

    private final OidcClient client = new OidcClient();

    @Mapping("/login/oauth2/authorization/{provider}")
    public void authorize(Context ctx, @Path("provider") String provider) {
        OidcProvider target = providers.get(provider);
        if (target == null || !target.enabled()) {
            ctx.status(404);
            ctx.output("Unknown or disabled provider: " + provider);
            return;
        }

        String state = randomToken();
        String nonce = randomToken();
        ctx.sessionSet("oidc_state", state);
        ctx.sessionSet("oidc_nonce", nonce);
        ctx.sessionSet("oidc_provider", provider);
        ctx.redirect(target.authorizationUrl(state, nonce));
    }

    @Mapping("/login/oauth2/code/{provider}")
    public void callback(Context ctx, @Path("provider") String provider) {
        OidcProvider target = providers.get(provider);
        if (target == null || !target.enabled()) {
            ctx.status(404);
            ctx.output("Unknown or disabled provider: " + provider);
            return;
        }

        String state = ctx.param("state");
        String expectedState = (String) ctx.session("oidc_state");
        if (expectedState == null || state == null || !expectedState.equals(state)) {
            ctx.status(400);
            ctx.output("OAuth2 state mismatch");
            return;
        }

        String error = ctx.param("error");
        if (error != null && !error.isBlank()) {
            ctx.status(400);
            ctx.output("OAuth2 error from provider: " + error
                    + " (" + ctx.param("error_description") + ")");
            return;
        }

        String code = ctx.param("code");
        if (code == null || code.isBlank()) {
            ctx.status(400);
            ctx.output("OAuth2 authorization code missing");
            return;
        }

        String nonce = (String) ctx.session("oidc_nonce");
        try {
            OidcUser user = client.exchange(target, code, nonce);
            ctx.sessionSet("user", user.toMap());
            ctx.redirect("/");
        } catch (OidcException e) {
            ctx.status(502);
            ctx.output("OIDC exchange failed: " + e.getMessage());
        }
    }

    @Mapping("/logout")
    public void logout(Context ctx) {
        ctx.sessionClear();
        ctx.redirect("/");
    }

    private static String randomToken() {
        byte[] bytes = new byte[24];
        RANDOM.nextBytes(bytes);
        return Base64.getUrlEncoder().withoutPadding().encodeToString(bytes);
    }
}
