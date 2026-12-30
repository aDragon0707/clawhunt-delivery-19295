class Lot < ActiveRecord::Base
 has_one :inspection
 validates :quantity,numericality:{only_integer:true,greater_than:0}
 def quota
   [quantity,[5,(quantity+19)/20].max].min
 end
 def snapshot
   attributes.slice('code','product','quantity','state','checked','faults','lock_version').merge('quota'=>quota)
 end
 
end
