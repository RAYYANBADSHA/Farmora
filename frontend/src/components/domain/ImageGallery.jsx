import { useState } from "react";

export default function ImageGallery({ images, alt }) {
  const [activeIndex, setActiveIndex] = useState(0);

  if (!images || images.length === 0) {
    return <div className="w-full aspect-[4/3] bg-forest-light" />;
  }

  const goTo = (index) => setActiveIndex((index + images.length) % images.length);

  return (
    <div>
      <div className="relative">
        <img
          src={images[activeIndex].image}
          alt={`${alt} — photo ${activeIndex + 1} of ${images.length}`}
          className="w-full aspect-[4/3] object-cover"
        />
        {images.length > 1 && (
          <>
            <button
              type="button"
              onClick={() => goTo(activeIndex - 1)}
              aria-label="Previous photo"
              className="absolute left-2 top-1/2 -translate-y-1/2 bg-paper/90 hover:bg-paper text-ink w-8 h-8 flex items-center justify-center"
            >
              &larr;
            </button>
            <button
              type="button"
              onClick={() => goTo(activeIndex + 1)}
              aria-label="Next photo"
              className="absolute right-2 top-1/2 -translate-y-1/2 bg-paper/90 hover:bg-paper text-ink w-8 h-8 flex items-center justify-center"
            >
              &rarr;
            </button>
            {/* Image counter — per Baymard Institute's documented ecommerce
                gallery guideline: always show current position + total. */}
            <span className="absolute bottom-2 right-2 bg-ink/70 text-paper text-xs font-mono px-2 py-1">
              {activeIndex + 1} / {images.length}
            </span>
          </>
        )}
      </div>

      {images.length > 1 && (
        <div className="flex gap-2 mt-2 overflow-x-auto">
          {images.map((img, i) => (
            <button
              key={img.id}
              type="button"
              onClick={() => setActiveIndex(i)}
              className={`shrink-0 w-16 h-16 overflow-hidden border-2 transition ${
                i === activeIndex ? "border-ink" : "border-transparent opacity-60 hover:opacity-100"
              }`}
            >
              <img src={img.image} alt="" className="w-full h-full object-cover" />
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
