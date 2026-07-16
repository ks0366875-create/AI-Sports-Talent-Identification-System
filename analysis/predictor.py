import json

def scale_value(val, min_val, max_val, invert=False):
    """
    Scales a value between min_val and max_val to a score of 0-100.
    Clamps the result to [0, 100].
    """
    if val is None:
        return 50.0  # Return average score if metric is missing
    
    if invert:
        # Lower is better (e.g., dash times, where min_val is worst and max_val is best)
        score = ((min_val - val) / (min_val - max_val)) * 100
    else:
        # Higher is better (e.g., jumps, strengths, where min_val is worst and max_val is best)
        score = ((val - min_val) / (max_val - min_val)) * 100
        
    return float(max(0.0, min(100.0, score)))

def calculate_talent_report(profile, stats, video_metrics=None):
    """
    Calculates sport compatibility ratings and overall Talent Score.
    Adjusts standard performance thresholds based on age and gender.
    """
    age = profile.age if profile else 18
    gender = profile.gender if profile else 'Male'
    
    # Adjust thresholds based on age (youth scaling factor)
    # Target values grow up to age 18
    age_factor = min(1.0, max(0.6, age / 18.0))
    
    # Gender-specific standard bounds
    is_female = (gender.lower() == 'female')
    
    # Base Benchmarks: (min, max) for 0 to 100 scaling
    # We apply gender and age adjustments to these benchmarks
    if is_female:
        benchmarks = {
            'height': (150.0, 190.0),       # cm
            'wingspan': (150.0, 190.0),     # cm
            'vertical_jump': (20.0 * age_factor, 65.0 * age_factor),  # cm
            'dash_40yd': (7.0, 4.8),        # seconds (inverted)
            'agility_3cone': (10.5, 7.5),   # seconds (inverted)
            'grip_strength': (15.0 * age_factor, 45.0 * age_factor),  # kg
            'push_ups': (5 * age_factor, 40 * age_factor),            # reps
            'beep_test': (3 * age_factor, 11 * age_factor),           # level
        }
    else:
        # Male / Other default
        benchmarks = {
            'height': (160.0, 205.0),       # cm
            'wingspan': (160.0, 210.0),     # cm
            'vertical_jump': (30.0 * age_factor, 95.0 * age_factor),  # cm
            'dash_40yd': (6.5, 4.3),        # seconds (inverted)
            'agility_3cone': (9.8, 6.7),    # seconds (inverted)
            'grip_strength': (25.0 * age_factor, 70.0 * age_factor),  # kg
            'push_ups': (10 * age_factor, 60 * age_factor),           # reps
            'beep_test': (4 * age_factor, 14 * age_factor),           # level
        }

    # Extract profiles or use default mid-point values if profile/stats missing
    h_val = profile.height if profile else 175.0
    w_val = profile.weight if profile else 70.0
    span_val = profile.wingspan if (profile and profile.wingspan) else h_val
    
    v_jump = stats.vertical_jump if (stats and stats.vertical_jump) else None
    dash = stats.dash_40yd if (stats and stats.dash_40yd) else None
    agility = stats.agility_3cone if (stats and stats.agility_3cone) else None
    grip = stats.grip_strength if (stats and stats.grip_strength) else None
    push = stats.push_ups if (stats and stats.push_ups) else None
    beep = stats.beep_test if (stats and stats.beep_test) else None

    # Video analytics metrics (use defaults if none supplied)
    v_agility = video_metrics.get('agility_index', 50.0) if video_metrics else 50.0
    v_intensity = video_metrics.get('intensity_index', 50.0) if video_metrics else 50.0
    v_coord = video_metrics.get('coordination_index', 50.0) if video_metrics else 50.0

    # Calculate individual dimension scores (0-100)
    scores = {
        'height': scale_value(h_val, *benchmarks['height']),
        'wingspan': scale_value(span_val, *benchmarks['wingspan']),
        'vertical_jump': scale_value(v_jump, *benchmarks['vertical_jump']),
        'dash_40yd': scale_value(dash, benchmarks['dash_40yd'][0], benchmarks['dash_40yd'][1], invert=True),
        'agility_3cone': scale_value(agility, benchmarks['agility_3cone'][0], benchmarks['agility_3cone'][1], invert=True),
        'grip_strength': scale_value(grip, *benchmarks['grip_strength']),
        'push_ups': scale_value(push, *benchmarks['push_ups']),
        'beep_test': scale_value(beep, *benchmarks['beep_test']),
        'video_agility': v_agility,
        'video_intensity': v_intensity,
        'video_coordination': v_coord,
    }

    # Define sport profile compatibility weights
    # Weights must sum to 1.0 for each sport
    sport_weights = {
        'Basketball': {
            'height': 0.20, 'wingspan': 0.15, 'vertical_jump': 0.25, 
            'agility_3cone': 0.15, 'dash_40yd': 0.10, 'video_coordination': 0.15
        },
        'Sprinting': {
            'dash_40yd': 0.45, 'agility_3cone': 0.10, 'vertical_jump': 0.15, 
            'video_intensity': 0.15, 'video_agility': 0.15
        },
        'Soccer': {
            'beep_test': 0.35, 'dash_40yd': 0.15, 'agility_3cone': 0.20, 
            'video_agility': 0.15, 'video_coordination': 0.15
        },
        'Gymnastics': {
            # Low height is actually better, let's reverse the height score effect for Gymnastics
            'height_inv': 0.15, 'push_ups': 0.30, 'grip_strength': 0.20, 
            'vertical_jump': 0.15, 'video_coordination': 0.20
        },
        'Rowing': {
            'height': 0.20, 'wingspan': 0.15, 'beep_test': 0.25, 
            'grip_strength': 0.25, 'video_intensity': 0.15
        },
        'Tennis': {
            'agility_3cone': 0.30, 'dash_40yd': 0.15, 'grip_strength': 0.15, 
            'vertical_jump': 0.10, 'video_coordination': 0.15, 'video_agility': 0.15
        },
        'Weightlifting': {
            'grip_strength': 0.35, 'push_ups': 0.30, 'video_intensity': 0.15, 
            # Heavy weight relative to height (BMI proxy)
            'bmi_proxy': 0.20
        },
        'Cricket': {
            'grip_strength': 0.25, 'dash_40yd': 0.25, 'vertical_jump': 0.10, 
            'video_coordination': 0.25, 'video_agility': 0.15
        },
        'Kabaddi': {
            'grip_strength': 0.30, 'agility_3cone': 0.25, 'push_ups': 0.20, 
            'video_agility': 0.15, 'video_intensity': 0.10
        },
        'Volleyball': {
            'vertical_jump': 0.40, 'wingspan': 0.20, 'height': 0.15, 
            'video_coordination': 0.15, 'video_agility': 0.10
        }
    }

    # Gymnastics Inverse Height: low height = high score
    scores['height_inv'] = 100.0 - scores['height']
    
    # Weightlifting BMI proxy: weight (kg) divided by height (m) squared
    h_meters = h_val / 100.0
    bmi = w_val / (h_meters ** 2) if h_meters > 0 else 22.0
    # Ideal weightlifting mass index target: high muscle density
    scores['bmi_proxy'] = scale_value(bmi, 18.0, 32.0)

    # Compute compatibility for each sport
    compatibilities = {}
    for sport, weights in sport_weights.items():
        compat_score = 0.0
        weight_sum = 0.0
        for metric, weight in weights.items():
            compat_score += scores.get(metric, 50.0) * weight
            weight_sum += weight
        compatibilities[sport] = round(compat_score / weight_sum, 1)

    # Find the top recommended sport
    recommended_sport = max(compatibilities, key=compatibilities.get)
    
    # Calculate overall Talent Score:
    # Represents the athlete's peak compatibility score, showcasing their maximum athletic potential.
    talent_score = round(max(compatibilities.values()), 1)

    # Generate custom descriptive feedback text
    feedbacks = {
        'Basketball': "Exceptional physical frame with outstanding reach and vertical explosion. Excellent fit for basketball, utilizing height and defensive wingspan to dominate the court.",
        'Sprinting': "Phenomenal raw speed and ground reaction force. High acceleration capacity. Ideal for short-distance track events and athletic roles requiring maximum explosive velocity.",
        'Soccer': "Superb cardiovascular engine combined with strong multi-directional agility. High tactical work rate potential. Highly compatible with soccer mid-field or attacking roles.",
        'Gymnastics': "Outstanding relative upper body strength, low center of gravity, and perfect coordination metrics. Displays the balance and rotational agility suited for high-level gymnastics.",
        'Rowing': "Long levers (height/wingspan) combined with exceptional grip leverage and aerobic endurance. Excellent candidate for sweep or sculling rowing teams.",
        'Tennis': "Superb lateral acceleration, split-second agility responses, and robust grip endurance. Highly suited for racket sports requiring rapid court coverage and stroke power.",
        'Weightlifting': "Incredible absolute strength density and grip capacity. Solid biomechanical frame for force generation. Recommended for powerlifting or Olympic weightlifting disciplines.",
        'Cricket': "Superb hand-eye coordination timing and grip power. Strong running speed between bases. Highly suited for Cricket bat-and-ball disciplines and reaction-based fielding roles.",
        'Kabaddi': "Exceptional grappling grip strength, rapid agility response, and high muscle endurance. Excellent biomechanical compatibility for Kabaddi raiding and defensive locks.",
        'Volleyball': "Incredible vertical jumping explosion, combined with a long wingspan and high reaching frame. Ideal match for Volleyball spiking, blocking, and rapid dig setups."
    }
    
    feedback = feedbacks.get(recommended_sport, f"Shows multi-sport versatility with an exceptional general physical index. Strong athletic profile.")

    return {
        'talent_score': talent_score,
        'recommended_sport': recommended_sport,
        'sport_compatibility': json.dumps(compatibilities),
        'feedback': feedback,
        'dimension_scores': scores
    }
