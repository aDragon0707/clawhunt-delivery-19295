class DeskController < ApplicationController
 def index
   @lots=scope.to_a
   @recent=Inspection.includes(:lot).order(id: :desc).limit(8)
 end
 def data
   render json:scope.map(&:snapshot)
 end
 def scope
   list=Lot.order(:code)
   list=list.where(code:params[:code]) if params[:code].present?
   list=list.where(state:params[:state]) if params[:state].present?
   list
 end
 ##SOLUTION
 def examine
   lot=Lot.find_by!(code:params[:code])
   success=lot.record!(natural!(:checked),natural!(:faults),natural!(:version))
   return render(json:{error:"批次已关闭或版本不一致"},status:409) unless success
   respond_ok(lot.snapshot)
 end
 def history
   render json:Inspection.includes(:lot).order(:id).map{|i|{code:i.lot.code,checked:i.checked,faults:i.faults,result:i.result}}
 end
end
