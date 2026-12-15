import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ListingGallery } from "./ListingGallery";

describe("ListingGallery", () => {
  it("labels approved AI demo assets and opens the photo in a fullscreen dialog", () => {
    render(<ListingGallery title="חניה" photos={[
      { url: "/media/approved.webp", alt: "חניה מקורה עם שער · תמונת הדגמה שנוצרה בבינה מלאכותית", aiGeneratedDemoAsset: true },
    ]} />);

    const photo = screen.getByRole("img", { name: /חניה מקורה עם שער/ });
    expect(photo).toHaveAttribute("loading", "lazy");
    expect(photo).toHaveAttribute("decoding", "async");
    expect(screen.getAllByText("נוצר ב־AI · להמחשה")[0]).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "הצגת כל התמונות" }));
    expect(screen.getByRole("dialog", { name: "גלריית חניה" })).toBeVisible();
  });
});
