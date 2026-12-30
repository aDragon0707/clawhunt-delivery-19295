[['Q-401','陶瓷绝缘环',1000],['Q-402','压铸端盖',389],['Q-403','硅胶垫圈',4],['Q-404','铝制支架',640],['Q-405','冲压铜片',1530],['Q-406','不锈钢套筒',94]].each do |code,product,qty|
 Lot.find_or_create_by!(code:code){|x|x.product=product;x.quantity=qty}
end
