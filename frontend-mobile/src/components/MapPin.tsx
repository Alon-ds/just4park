import React from "react";
import Svg, { Path, Circle } from "react-native-svg";

type Props = { color: string; size?: number; selected?: boolean };

/** Water-drop marker with white center dot. No text, no price (per spec). */
export function MapPin({ color, size = 28, selected = false }: Props) {
  const w = selected ? size + 8 : size;
  const h = Math.round(w * 1.35);
  return (
    <Svg width={w} height={h} viewBox="0 0 28 38" fill="none">
      {/* Drop body */}
      <Path
        d="M14 1C7.4 1 2 6.4 2 13c0 8.5 10.3 22 11.2 23a1 1 0 0 0 1.6 0C15.7 35 26 21.5 26 13 26 6.4 20.6 1 14 1z"
        fill={color}
        stroke="#FFFFFF"
        strokeWidth={1.5}
      />
      {/* White center dot */}
      <Circle cx={14} cy={13} r={4} fill="#FFFFFF" />
    </Svg>
  );
}
