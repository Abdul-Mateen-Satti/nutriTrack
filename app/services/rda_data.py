# app/services/rda_data.py

# Simplified adult RDA values (ages 19-50), sourced from NIH Office of Dietary Supplements.
RDA_TABLE = {
    "male": {
        "vitamin_c_mg": 90, "vitamin_d_mcg": 15, "vitamin_a_mcg": 900,
        "vitamin_b12_mcg": 2.4, "calcium_mg": 1000, "iron_mg": 8,
        "magnesium_mg": 400, "zinc_mg": 11,
    },
    "female": {
        "vitamin_c_mg": 75, "vitamin_d_mcg": 15, "vitamin_a_mcg": 700,
        "vitamin_b12_mcg": 2.4, "calcium_mg": 1000, "iron_mg": 18,
        "magnesium_mg": 310, "zinc_mg": 8,
    },
}