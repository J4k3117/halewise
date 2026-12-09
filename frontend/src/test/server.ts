import { setupServer } from "msw/node";

import { defaultHandlers } from "./handlers";

/** MSW server shared by all DOM tests (started in `setup.ts`). */
export const server = setupServer(...defaultHandlers);
