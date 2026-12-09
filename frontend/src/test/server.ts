// SPDX-License-Identifier: AGPL-3.0-only

import { setupServer } from "msw/node";

import { defaultHandlers } from "./handlers";

/** MSW server shared by all DOM tests (started in `setup.ts`). */
export const server = setupServer(...defaultHandlers);
