import { shallowRef } from "vue";
import { RealDesk } from "./desk";

/** The real desk, as soon as it is there. Until then, and on small phones, the recording does the work. */
export const real = shallowRef<RealDesk>();
export const loading = shallowRef(false);

/** Python and the desk are about 14 MB, so nobody has to load them who is on a phone or saves data. */
export function fetchTheRealDesk() {
  const saves = (navigator as Navigator & { connection?: { saveData?: boolean } }).connection?.saveData;
  if (saves || matchMedia("(max-width: 860px)").matches) return;
  loading.value = true;
  RealDesk.open()
    .then((desk) => (real.value = desk))
    .catch((error) => console.warn("The page goes on with the recording:", error))
    .finally(() => (loading.value = false));
}
