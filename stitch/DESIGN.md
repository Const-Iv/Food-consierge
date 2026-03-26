# Design System Strategy: The Culinary Curator

This design system is a bespoke framework crafted for a high-end Food Concierge experience. It rejects the sterility of standard "app-builder" interfaces in favor of a warm, editorial aesthetic that feels like a private sommelier or a personal chef. By prioritizing tonal depth over rigid borders and leveraging sophisticated typography, we create an environment that is as appetizing as it is authoritative.

---

### 1. Creative North Star: "The Digital Maître D’"
The design system operates on the principle of **The Digital Maître D’**. Like a world-class host, the UI should feel invisible yet indispensable. We achieve this through:
*   **Intentional Asymmetry:** Breaking the 12-column grid with overlapping food photography and "bleeding" headers to create a dynamic, editorial feel.
*   **Bespoke Layering:** Moving away from flat surfaces to a world of "stacked fine paper," where depth is communicated through subtle shifts in cream and clay tones.
*   **Data Elegance:** Turning "risk indicators" and "confidence scores" into sophisticated graphic marks rather than generic progress bars.

---

### 2. Color & Atmospheric Theory
Our palette moves beyond simple branding; it defines the temperature of the experience.

*   **Primary (Terracotta - `#9f402d`):** Used for "Appetizing Actions." This earthy red stimulates the appetite and signals premium craftsmanship.
*   **Secondary (Deep Amber - `#795900`):** Reserved for "Confidence & Quality." Use this for high-match scores and "chef-recommended" badges.
*   **Surface (Cream - `#fefccf` / `#fefccf`):** Our canvas. It provides a warm, organic alternative to clinical white, making imagery pop.

#### The "No-Line" Rule
**Explicit Instruction:** Do not use 1px solid borders to section content. Boundaries must be defined solely through background color shifts. To separate a card from the background, use `surface-container-low` on a `surface` background. For high-priority data blocks, use `surface-container-highest`.

#### The "Glass & Gradient" Rule
Floating elements (like a sticky "Book Now" bar) must utilize Glassmorphism. Use `surface` at 80% opacity with a `20px` backdrop-blur. For primary CTAs, apply a subtle linear gradient from `primary` (`#9f402d`) to `primary_container` (`#e2725b`) at a 135-degree angle to provide a three-dimensional "glow."

---

### 3. Typography: Editorial Authority
We pair the intellectual weight of a serif with the functional clarity of a sans-serif.

*   **Display & Headline (Noto Serif / Playfair):** Use `display-lg` (3.5rem) for hero moments and `headline-md` (1.75rem) for recipe or restaurant titles. This conveys a "published" quality.
*   **Body & Titles (Inter):** Use `body-lg` (1rem) for descriptions. Inter’s tall x-height ensures readability even on small mobile screens.
*   **The Power Scale:** Always maintain a high contrast between display and body sizes. A `headline-lg` should feel significantly more "important" than the `body-lg` beneath it to guide the user's eye instantly to the decision-making data.

---

### 4. Elevation & Depth: Tonal Layering
In this design system, shadows are a last resort, not a default.

*   **The Layering Principle:** Stacking defines hierarchy.
    *   **Level 0:** `surface` (The base page).
    *   **Level 1:** `surface-container-low` (Secondary content blocks).
    *   **Level 2:** `surface-container-highest` (Primary interactive cards).
*   **Ambient Shadows:** When an element must float (e.g., a modal or a primary action button), use a shadow color tinted with `#1d1d03` (on-surface) at 6% opacity with a `32px` blur and `8px` Y-offset. This mimics natural light hitting a physical menu.
*   **The "Ghost Border" Fallback:** If accessibility requires a border, use `outline-variant` at 15% opacity. Never use pure black or high-contrast grey.

---

### 5. Components: Bespoke Elements

#### Cards & Lists
*   **The Cardinal Rule:** No dividers. Use Spacing `8` (2.75rem) to separate distinct culinary categories. Use Spacing `3` (1rem) for internal card padding.
*   **Rounding:** Apply `DEFAULT` (1rem/16px) to small cards and `lg` (2rem/32px) to hero image containers to soften the visual impact.

#### Decision-Data Chips
*   **Confidence Scores:** Encased in `secondary_container` (`#ffbf00`) with `on_secondary_container` text. Use `full` (9999px) rounding.
*   **Risk Indicators:** Use `error_container` (`#ffdad6`) with a "Ghost Border" of `error`.

#### Inputs & Fields
*   **Style:** `surface_container_highest` background with no border. On focus, transition to a 1px `primary` ghost border (20% opacity).
*   **Labels:** Always use `label-md` in `on_surface_variant` for a sophisticated, understated look.

#### Signature Component: The "Concierge Sheet"
A bottom sheet utilizing the `xl` (3rem) corner radius on the top edges. It should use the Glassmorphism rule to allow the colorful food photography beneath it to "glow" through the cream-colored sheet.

---

### 6. Do’s and Don’ts

#### Do:
*   **Do** use asymmetrical margins. If the left margin is Spacing `6`, try a Spacing `8` for a specific headline to create editorial tension.
*   **Do** use high-quality, "macro" food photography that bleeds off the edge of the screen.
*   **Do** use `primary_fixed` for subtle background highlights behind text to indicate "new" or "featured" items.

#### Don’t:
*   **Don’t** use standard Material Design "Drop Shadows." They feel cheap and "techy" rather than "premium."
*   **Don’t** use pure black (`#000000`) for text. Use `on_background` (`#1d1d03`) to maintain the warmth of the cream canvas.
*   **Don’t** use icons as the primary way to communicate quality. Use the typography scale and color shifts to lead the user.