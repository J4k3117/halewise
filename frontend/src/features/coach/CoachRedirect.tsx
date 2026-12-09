// SPDX-License-Identifier: AGPL-3.0-only

import { useEffect } from "react";
import { useLocation, useNavigate } from "react-router";

import { openCoach, type CoachRequest } from "../../lib/chat";

/** A message handed over in the location state (`navigate("/coach", { state: { message, image? } })`). */
function handedOver(state: unknown): CoachRequest | undefined {
  if (typeof state !== "object" || state === null || !("message" in state)) {
    return undefined;
  }
  const { message, image } = state as { message?: unknown; image?: unknown };
  if (typeof message !== "string" || message.trim() === "") {
    return undefined;
  }
  return typeof image === "string" && image.startsWith("data:image/") ? { message, image } : { message };
}

/**
 * `/coach` (and the old `/trainer`) from links: there is no coach page any more, so it opens the coach window on the
 * start page (with a handed-over message, if any).
 */
export default function CoachRedirect() {
  const location = useLocation();
  const navigate = useNavigate();
  useEffect(() => {
    openCoach(handedOver(location.state));
    void navigate("/", { replace: true });
  }, [location.state, navigate]);
  return null;
}
