import "jsr:@supabase/functions-js/edge-runtime.d.ts";
import { createClient } from "npm:@supabase/supabase-js@2.39.3";

const corsHeaders = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "GET, POST, PUT, DELETE, OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type, Authorization, X-Client-Info, Apikey",
};

interface RecommendationRequest {
  lat: number;
  lon: number;
  time_budget_min?: number;
  budget_limit_rub?: number;
  occasion_type?: string;
  service_mode?: string;
  goal_type?: string;
}

Deno.serve(async (req: Request) => {
  if (req.method === "OPTIONS") {
    return new Response(null, {
      status: 200,
      headers: corsHeaders,
    });
  }

  try {
    const supabaseClient = createClient(
      Deno.env.get("SUPABASE_URL") ?? "",
      Deno.env.get("SUPABASE_ANON_KEY") ?? "",
      {
        global: {
          headers: { Authorization: req.headers.get("Authorization")! },
        },
      }
    );

    const {
      data: { user },
    } = await supabaseClient.auth.getUser();

    if (!user) {
      return new Response(
        JSON.stringify({ error: "Unauthorized" }),
        {
          status: 401,
          headers: { ...corsHeaders, "Content-Type": "application/json" },
        }
      );
    }

    const requestData: RecommendationRequest = await req.json();

    const { data: userProfile } = await supabaseClient
      .from("users")
      .select("*")
      .eq("id", user.id)
      .single();

    const { data: preferences } = await supabaseClient
      .from("user_preference_profiles")
      .select("*")
      .eq("user_id", user.id)
      .single();

    const { data: restrictions } = await supabaseClient
      .from("user_restriction_profiles")
      .select("*")
      .eq("user_id", user.id)
      .single();

    const { data: venues, error: venuesError } = await supabaseClient
      .from("venues")
      .select("*")
      .eq("status", "active")
      .eq("city_id", userProfile?.city_id || "moscow")
      .limit(10);

    if (venuesError) throw venuesError;

    const scoredVenues = venues.map((venue: any, index: number) => {
      const distanceScore = 1 - (index * 0.1);
      const budgetFit = calculateBudgetFit(
        venue.avg_check_rub,
        preferences?.budget_max_rub || 1200
      );
      const venueScore = (distanceScore * 0.4) + (budgetFit * 0.6);

      return {
        ...venue,
        venue_score: venueScore,
        relationship_type: index === 0 ? "familiar" : "new",
        relationship_label: index === 0 ? "Ваше место" : "Новое место для вас",
        eta_minutes: 8 + index * 3,
        fit_explanation: generateExplanation(venue, index, preferences),
        menu_options: generateMenuOptions(venue, restrictions),
        risk_note: "Соусы лучше уточнить",
        confidence_level: "high",
      };
    });

    const topVenues = scoredVenues
      .sort((a: any, b: any) => b.venue_score - a.venue_score)
      .slice(0, 3);

    const { error: requestError } = await supabaseClient
      .from("recommendation_requests")
      .insert([
        {
          user_id: user.id,
          lat: requestData.lat,
          lon: requestData.lon,
          time_budget_min: requestData.time_budget_min || 35,
          budget_limit_rub: requestData.budget_limit_rub || 1000,
          occasion_type: requestData.occasion_type,
          service_mode: requestData.service_mode || "dine_in",
          goal_type: requestData.goal_type || "quick_meal",
          context_snapshot: requestData,
        },
      ]);

    const response = {
      request_summary: {
        geo_context: "current_location",
        time_constraint_min: requestData.time_budget_min || 35,
        budget_limit: requestData.budget_limit_rub || 1000,
      },
      composition_summary: {
        total_results: topVenues.length,
        familiar_count: topVenues.filter((v: any) => v.relationship_type === "familiar").length,
        new_count: topVenues.filter((v: any) => v.relationship_type === "new").length,
      },
      results: topVenues,
    };

    return new Response(JSON.stringify(response), {
      headers: {
        ...corsHeaders,
        "Content-Type": "application/json",
      },
    });
  } catch (error) {
    console.error("Error:", error);
    return new Response(
      JSON.stringify({ error: error.message }),
      {
        status: 500,
        headers: { ...corsHeaders, "Content-Type": "application/json" },
      }
    );
  }
});

function calculateBudgetFit(avgCheck: number, maxBudget: number): number {
  if (avgCheck <= maxBudget) {
    return 1.0;
  }
  const excess = avgCheck - maxBudget;
  const penalty = excess / maxBudget;
  return Math.max(0, 1 - penalty);
}

function generateExplanation(venue: any, index: number, preferences: any) {
  const explanations = [
    {
      short: "Рядом, быстро, подходит под ваш запрос",
      bullets: [
        `${8 + index * 3} минут пешком`,
        "Можно уложиться в 35 минут",
        "Средний чек в бюджете",
        "Подходит под ваши предпочтения",
      ],
    },
    {
      short: "Похоже на ваши удачные выборы",
      bullets: [
        `${8 + index * 3} минут пешком`,
        "Хорошие отзывы",
        "Быстрое обслуживание",
        "Подходящая кухня",
      ],
    },
  ];
  return explanations[index % 2];
}

function generateMenuOptions(venue: any, restrictions: any) {
  return [
    {
      id: 1,
      title: "Легкий белковый",
      items: [
        { name: "Курица с рисом", price: 620 },
        { name: "Овощной салат", price: 240 },
      ],
      total_price: 860,
      total_kcal: 540,
      total_protein: 38,
    },
    {
      id: 2,
      title: "Сытный вариант",
      items: [
        { name: "Салат с лососем", price: 710 },
        { name: "Вода", price: 120 },
      ],
      total_price: 830,
      total_kcal: 410,
      total_protein: 31,
    },
  ];
}
