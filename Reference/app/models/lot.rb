class Lot < ActiveRecord::Base
 has_one :inspection
 validates :quantity,numericality:{only_integer:true,greater_than:0}
 def quota
   [quantity,[5,(quantity+19)/20].max].min
 end
 def snapshot
   attributes.slice('code','product','quantity','state','checked','faults','lock_version').merge('quota'=>quota)
 end
 ##FEATURE
 def record!(count,bad,version)
   self.class.transaction do
     reload
     next false unless state=='pending' && lock_version==version
     raise ArgumentError if count<quota || count>quantity || bad>count
     outcome=bad*100<=count*2 ? 'pass' : 'hold'
     update!(checked:count,faults:bad,state:outcome)
     create_inspection!(checked:count,faults:bad,result:outcome)
     true
   end
 end
end
