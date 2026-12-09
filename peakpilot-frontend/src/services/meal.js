import api from "./api";

export const getLatestMealPlan = async () => {
  const response = await api.get("/api/latest-meal-plan");
  return response.data;
};

export const regenerateMealPlan = async () => {
  const response = await api.post("/api/regenerate-meal-plan");
  return response.data;
};

export const getDietCheck = async () => {
  const response = await api.get("/api/diet-check");
  return response.data;
};

// Gemini returns macros as "160g" or 160: always show "160g".
export const formatGrams = (value) => {
  if (value === null || value === undefined || value === "") return "--";
  const text = String(value).trim();
  return /g$/i.test(text) ? text : `${text}g`;
};
