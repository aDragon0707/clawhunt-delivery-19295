class ApplicationController < ActionController::Base
  protect_from_forgery with: :exception
  rescue_from ActiveRecord::RecordNotFound do
    render json: {error: "记录不存在"}, status: 404
  end
  rescue_from ActiveRecord::RecordNotUnique, ActiveRecord::StaleObjectError do
    render json: {error: "状态已变化，请刷新"}, status: 409
  end
  rescue_from ActiveRecord::RecordInvalid, ArgumentError, ActionController::ParameterMissing do
    render json: {error: "字段不合法，请检查数字及范围"}, status: 422
  end
  private
  def natural!(field)
    raw=params.require(field).to_s
    raise ArgumentError unless raw.match?(/\A(?:0|[1-9][0-9]{0,7})\z/)
    Integer(raw,10)
  end
  def respond_ok(payload)
    respond_to do |f|
      f.json {render json: payload}
      f.html {redirect_to root_path, status: :see_other, notice: "更新已保存"}
    end
  end
end
