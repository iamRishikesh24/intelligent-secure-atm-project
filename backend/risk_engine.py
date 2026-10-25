def calculate_risk(amount, recent_count, failed_attempts, balance):
    score=0; reasons=[]
    if amount>15000: score+=2; reasons.append("High withdrawal amount")
    elif amount>10000: score+=1; reasons.append("Above-normal withdrawal amount")
    if recent_count>=3: score+=3; reasons.append("High transaction velocity")
    elif recent_count==2: score+=2; reasons.append("Repeated withdrawals")
    if failed_attempts>0: score+=min(failed_attempts,3); reasons.append("Authentication failure")
    if balance>0 and amount>balance*0.5: score+=2; reasons.append("Large share of balance")
    level="LOW" if score<=2 else ("MEDIUM" if score<=5 else "HIGH")
    return score,level,reasons
