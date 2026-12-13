import { useMutation } from "@tanstack/react-query";
import { client, unwrapEnvelope } from "../../api/client";

/**
 * Sign in by work email, or straight back into an account this device already knows.
 * The roles come from the account on the server, never from the screen.
 */
export function useSignIn() {
  return useMutation({
    mutationFn: async (who: { email: string } | { userId: string }) => {
      const res = await client.POST("/api/v1/auth/dev-login", {
        body: "email" in who ? { email: who.email } : { user_id: who.userId },
      });
      return unwrapEnvelope(res);
    },
  });
}
