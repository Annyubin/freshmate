const assets: [RegExp, string, string][] = [
  [/APPLES?|사과/i, "apples", "과일"],
  [/BANANA|바나나/i, "banana", "과일"],
  [/CARROT|당근/i, "carrot", "채소"],
  [/CUCUMBER|오이/i, "cucumber", "채소"],
  [/ORANGE|오렌지/i, "orange", "과일"],
  [/POTATO|감자/i, "potato", "채소"],
  [/TOMATO|토마토/i, "tomatoes", "채소"],
  [/ONION|양파/i, "onions", "채소"],
  [/MUSHROOM|버섯/i, "mushrooms", "채소"],
  [/YOGURT|요거트/i, "yogurt", "유제품"],
  [/SHREDDED|CHEESE|RICOTTA|COTTAGE/i, "shredded-cheese", "치즈"],
  [/SOUR CREAM|CREAM|BUTTERMILK/i, "cream", "유제품"],
  [/FLUID MILK|MILK|우유/i, "milk", "유제품"],
  [/MELON|WATERMELON|멜론|수박/i, "melon", "과일"],
  [/GREENS|SPINACH|LETTUCE|SALAD|샐러드/i, "leafy-greens", "채소"],
];

// Cute per-item illustrations for items without a photo above (checked in order).
const illustrations: [RegExp, string][] = [
  [/ASPARAGUS/i, "asparagus"], [/AVOCADO/i, "avocado"], [/BEANS/i, "beans"], [/BERR/i, "berries"],
  [/CAULIFLOWER WHOLE/i, "cauliflower"], [/BROCC|CAULI/i, "broccoli"], [/CABBAGE/i, "cabbage"], [/CELERY/i, "celery"],
  [/GRAPEFRUIT/i, "grapefruit"], [/GRAPE/i, "grapes"], [/LEMON/i, "lemon"], [/LIME/i, "lime"],
  [/TANGERINE|CLEMENTINE|CITRUS/i, "citrus"], [/HERB|BASIL|CILANT|PARSLEY|SPICE|SEASONING/i, "herbs"],
  [/KIWI/i, "kiwi"], [/MANGO/i, "mango"], [/PAPAYA/i, "papaya"], [/TROPICAL|PINEAPPLE/i, "tropical"],
  [/PEAR/i, "pear"], [/STONE FRUIT|PEACH|PLUM|NECTARINE|CHERR/i, "peach"], [/PEPPER/i, "pepper"],
  [/CORN/i, "corn"], [/SQUASH|PUMPKIN/i, "squash"], [/RADISH/i, "radish"], [/GARLIC/i, "garlic"],
  [/HONEYDEW|CANTALOUPE/i, "fruitmix"], [/FRUIT/i, "fruitmix"], [/VEGETABLE|PRODUCE/i, "vegmix"],
  [/TORTILLA|PITA|BREAD|MEXICAN/i, "tortilla"], [/JUICE|CIDER/i, "juice"], [/PASTA|PIZZA/i, "pasta"],
  [/DIP|SALSA|SAUCE|MARINADE/i, "dip"], [/CAKE|PUDDING|CANDY|PINTS|AEROSOL|NOVELT/i, "dessert"],
  [/SNACK|CRACKER|NUTS/i, "snack"], [/HERRING|FISH/i, "fish"],
];

export function productPhoto(name = "", category = "") {
  const match = assets.find(([pattern]) => pattern.test(name));
  if (match) return `/category-photos/${match[1]}.webp`;
  const drawn = illustrations.find(([pattern]) => pattern.test(name));
  if (drawn) return `/illustrations/${drawn[1]}.svg`;
  const label = `${category} ${name}`.toUpperCase();
  if (/EGG/.test(label)) return "/category-photos/eggs.webp";
  if (/DELI|CHEESE|CHEESES/.test(label)) return "/category-photos/deli.webp";
  if (/DAIRY|MILK|YOGURT|CREAM/.test(label)) return "/category-photos/dairy.webp";
  return "/category-photos/produce.webp";
}

export function productAsset(name = "") {
  const match = assets.find(([pattern]) => pattern.test(name));
  return match ? { src: `/category-photos/${match[1]}.webp`, category: match[2] } : null;
}
