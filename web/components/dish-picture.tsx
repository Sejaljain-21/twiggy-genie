import Image from "next/image";
import { kindOf } from "@/lib/format";

// Drawn by scripts/draw-dishes.mjs. The name of the dish always stands next to
// it, so there is nothing to read out.
export function DishPicture({
  name,
  className,
}: {
  name: string;
  className: string;
}) {
  const file = kindOf(name).toLowerCase().replaceAll(" ", "-");
  return (
    <Image
      src={`/dishes/${file}.webp`}
      alt=""
      width={480}
      height={480}
      unoptimized
      draggable={false}
      className={`object-cover ${className}`}
    />
  );
}
